"""The task board's work, as this app shows it.

The board holds the tasks and user stories a volunteer is given: Taiga keeps
the record, and this reads it and shows what it says. It is a read and nothing
else. An item on the board is created, changed, claimed and finished on the
board; this app never writes to it, sends it no credentials, and keeps no copy
of its own beyond a short cache.

The projection is strict: the row is built key by key, so a field the board
sends that was not expected is dropped rather than passed on. The board
unset, down, slow, or answering something we cannot read: there are no tasks,
and the card shows only this app's own list. It never raises for the board.

The page asks for the board more than once (the page, the nav bar, the card),
and a dead board must not be waited for each time. So one read has a budget of
READ_BUDGET seconds in all, passed down to every request; when it runs out the
rest is not read. And an answer that is incomplete, or empty because the board
failed, is remembered for INCOMPLETE_SECONDS, so the next calls do not ask a
board that has just failed.

A row is not a task of this app's own, and the work stays on the board. A volunteer
may take a row on here (`BoardClaim`) and finish it here, but only after one fresh
read of that item (`board_item`) shows it closed on the board: nothing is awarded on
doubt. This module is still the only place that talks to the board, and it still
never writes to it. This app's own list is for the extra, urgent task that the board
does not carry.
"""

import html
import json
import logging
import re
import threading
import time
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache

from .net import whole_answer

log = logging.getLogger(__name__)

TIMEOUT = 5
CACHE_SECONDS = 60  # a task changes now and then; a minute is soon enough
# One board_tasks() call, whatever it does (slug lookups, every list page, every
# description), may take this long in all. The page asks for the board up to
# three times (the page itself, the nav bar and the card), and a worker that is
# kept longer than gunicorn's 30 seconds is killed, so a dead board must not be
# waited for request by request.
READ_BUDGET = 8
# An answer with a project missing, or an empty one because the board failed, is
# remembered this long, so the next calls of the same page do not ask a board
# that has just failed again.
INCOMPLETE_SECONDS = 15
TASKS_PATH = "/api/v1/tasks"
STORIES_PATH = "/api/v1/userstories"
PAGE_SIZE = 100
MAX_DETAILS = 30  # the most items whose own page is read in one read
# An item's words are read again when the board says the item changed, and after an
# hour whatever it says. They are shown only on a row the board lists.
WORDS_SECONDS = 3600
BY_SLUG_PATH = "/api/v1/projects/by_slug"
PROJECT_ID_SECONDS = 3600  # a project's id does not change; an hour is plenty
BY_REF_PATHS = {"task": "/api/v1/tasks/by_ref", "story": "/api/v1/userstories/by_ref"}
# The id of a row: board:<project slug>:<task|story>:<number>. Checked strictly,
# so nothing else is ever put into an address sent to the board.
ITEM_ID = re.compile(r"\Aboard:([a-z0-9][a-z0-9_-]{0,99}):(task|story):([1-9][0-9]{0,9})\Z")

# The board's description is HTML: a paragraph or two, with the odd link in it.
# The card shows the words, not the markup, so the tags come off and the
# entities are read as the characters they stand for.
_BLOCKS = re.compile(r"</\s*(?:p|div|li|h[1-6])\s*>", re.IGNORECASE)
_BREAKS = re.compile(r"<\s*br\s*/?\s*>", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")


class Budget:
    """The time one read of the board may still take.

    It is made for one board_tasks() call and passed down, never kept between
    calls, so two requests or two threads never share one. Every request to the
    board asks it for its timeout: never more than TIMEOUT, and never more than
    what is left. With nothing left, it raises TimeoutError, which the readers
    treat as the board failing for that project."""

    def __init__(self, seconds=READ_BUDGET):
        self.deadline = time.monotonic() + seconds
        self.spent = False

    def expired(self):
        """Whether nothing is left. Once it has said so, the read is marked as
        cut short."""
        if time.monotonic() >= self.deadline:
            self.spent = True
        return self.spent

    def timeout(self):
        """The timeout for the next request, or TimeoutError when none is left."""
        if self.expired():
            raise TimeoutError("no time left for the request")
        return min(TIMEOUT, self.deadline - time.monotonic())


def _within(seconds, call):
    """Run `call()` and give up on it after `seconds`: TimeoutError.

    The timeout a request is given does not cover the lookup of the board's
    name: the system's resolver has no timeout of its own, so a name that will
    not resolve holds the request far longer than the budget, and a worker that
    is kept longer than gunicorn's 30 seconds is killed (the page answers 502
    for everyone). So the read runs on a thread of its own and this waits for
    it only as long as the budget allows. A read that is still going is left to
    end by itself and its answer is dropped. What `call` raises is raised here
    as it was: a mistake in this app's own code is not hidden."""
    box = []

    def run():
        try:
            box.append((True, call()))
        except BaseException as error:  # handed to the caller, not swallowed
            box.append((False, error))

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    if not box:
        raise TimeoutError(f"the board did not answer in {seconds} seconds")
    ok, value = box[0]
    if ok:
        return value
    raise value


def _timeout(budget):
    """The timeout for one request: the budget's, or TIMEOUT with no budget."""
    return budget.timeout() if budget is not None else TIMEOUT


def _base():
    """The task board's address, without a trailing slash."""
    return settings.VOLKIT_TASK_BOARD_URL.rstrip("/")


def _web_base():
    """Where the board's own pages are: the address a browser follows.

    The board's API and its pages are two addresses. The setting for the pages
    is the one that is right; without it, the API's address is used. It is the
    base of an item's page, for the kinds that have one (see ITEM_PAGES)."""
    web = settings.VOLKIT_TASK_BOARD_WEB_URL.strip().rstrip("/")
    return web or _base()


# The board's own page for one item, by kind: a path under the board's pages,
# with the project's slug and the item's number in it. A kind with no page of
# its own is None, and its rows carry no link.
#
# No kind has one that is known to work. The board's front end (Marten) keeps
# the chosen project in the browser and not in the address, has no page for a
# task at all, and opens a story only as `/board?story=<ref>` for whatever
# project the viewer has chosen, which can be another one. A link that opens
# another project's story is worse than none, so the row says nothing. When
# the board has a page for an item, the path goes here and nowhere else.
ITEM_PAGES = {"task": None, "story": None}


def item_url(row):
    """Where the board's own page for an item is, or the empty string.

    The row points where the work is done when the board has such a page. A row
    of a kind with no page, or without a project or a number, has no link: it
    says nothing rather than pointing at the board's front door or at a page
    that does not exist."""
    pattern = ITEM_PAGES.get(row.get("kind"))
    slug = row.get("project_slug") or ""
    ref = row.get("ref")
    if not pattern or not slug or not isinstance(ref, int) or isinstance(ref, bool):
        return ""
    return _web_base() + pattern.format(slug=urllib.parse.quote(slug, safe=""), ref=ref)


def projects():
    """The projects whose tasks are read: each an id or a slug, as it is set.

    The setting is a comma-separated list. Spaces and empty entries are
    ignored, so a single value is a list of one, as it always was."""
    entries = (entry.strip() for entry in settings.VOLKIT_TASK_BOARD_PROJECT.split(","))
    return [entry for entry in entries if entry]


def _tag():
    """The tag that narrows what is shown, or the empty string.

    The tag is optional. Set, only items that carry it are shown, and it is
    sent to the board and checked on every row. Empty, there is no filter on
    tags: the list of projects is what decides who the work is for."""
    return settings.VOLKIT_TASK_BOARD_TAG.strip()


def _known_id(entry):
    """A project's number when it can be had with no request: an id is its own
    number, and a slug's number may be kept from an earlier lookup. Otherwise
    nothing."""
    entry = str(entry).strip()
    if entry.isascii() and entry.isdigit():
        return int(entry)
    key = f"volkit:board:project-id:{_base()}:{urllib.parse.quote(entry, safe='')}"
    cached = cache.get(key)
    return cached if isinstance(cached, int) and not isinstance(cached, bool) else None


def _project_id(entry, budget=None):
    """The board's own number for a project, given as an id or as a slug.

    The board answers a project given as a slug with an error (400) on its
    task list, so a slug is looked up once and its id is kept for an hour. An
    id is used as it is, with no request. The lookup sends no credentials: the
    board answers it for a public project. A lookup that failed is not kept:
    the board may be up next time. Raises ValueError, OSError or KeyError when
    the board cannot say."""
    known = _known_id(entry)
    if known is not None:
        return known
    quoted = urllib.parse.quote(str(entry).strip(), safe="")
    req = urllib.request.Request(
        f"{_base()}{BY_SLUG_PATH}?slug={quoted}", headers={"Accept": "application/json"})
    with whole_answer(), urllib.request.urlopen(req, timeout=_timeout(budget)) as r:
        data = json.load(r)
    found = data.get("id") if isinstance(data, dict) else None
    if not isinstance(found, int) or isinstance(found, bool):
        raise ValueError("the board did not answer a project with a number")
    cache.set(f"volkit:board:project-id:{_base()}:{quoted}", found, PROJECT_ID_SECONDS)
    return found


def item_id(row):
    """The id of a row: `board:<project slug>:<task|story>:<number>`.

    The one place that builds it. It is this app's own, never a link, and it is
    what a claim on the item is kept under."""
    return f"board:{row.get('project_slug') or ''}:{row.get('kind')}:{row.get('ref')}"


def _initials(name):
    """The letters on a badge: the first letter of each of the first three
    words of a name, uppercased.

    The same rule the task board's own team card uses, so a name reads the
    same on both sides."""
    if not name:
        return ""
    return "".join(word[0] for word in name.split()[:3] if word).upper()


def _tags(tags):
    """The tags of a task: their names.

    The board sends each tag with its colour, as a pair. The colour is the
    board's business; this app shows the name."""
    names = []
    for tag in tags if isinstance(tags, list) else []:
        if isinstance(tag, (list, tuple)) and tag:
            name = tag[0]
        elif isinstance(tag, str):
            name = tag
        else:
            continue
        name = str(name).strip()
        if name:
            names.append(name)
    return names


def _text(value):
    """A field as text: a string, or the empty string."""
    return value.strip() if isinstance(value, str) else ""


def _plain(value):
    """The board's description as words.

    The board writes it as HTML. The card shows it as text, so the markup comes
    off, the paragraphs become line breaks, and the entities are read as the
    characters they stand for."""
    if not isinstance(value, str):
        return ""
    text = _BREAKS.sub("\n", value)
    text = _BLOCKS.sub("\n", text)
    text = _TAGS.sub(" ", text)
    text = html.unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _task(raw):
    """One task, as this app shows it.

    The fields below are the whole row. A field the board sends that is not
    one of them is dropped."""
    if not isinstance(raw, dict):
        raise ValueError("a task is not an object")
    status = raw.get("status_extra_info")
    status = status if isinstance(status, dict) else {}
    assignee = raw.get("assigned_to_extra_info")
    assignee = assignee if isinstance(assignee, dict) else {}
    story = raw.get("user_story_extra_info")
    story = story if isinstance(story, dict) else {}
    project = raw.get("project_extra_info")
    project = project if isinstance(project, dict) else {}
    name = _text(assignee.get("full_name_display"))
    ref = raw.get("ref")
    return {
        "ref": ref if isinstance(ref, int) else None,
        "title": _text(raw.get("subject")),
        "status": _text(status.get("name")),
        "is_closed": bool(status.get("is_closed")),
        "finished_date": _text(raw.get("finished_date")),
        "assignee": {"name": name, "initials": _initials(name)},
        "tags": _tags(raw.get("tags")),
        "story_ref": story.get("ref") if isinstance(story.get("ref"), int) else None,
        "story_subject": _text(story.get("subject")),
        "project_slug": _text(project.get("slug")),
        "project_name": _text(project.get("name")),
        "modified_date": _text(raw.get("modified_date")),
        "kind": "task",
    }


def _story(raw):
    """One user story, as this app shows it, in the shape of a task's row.

    The board keeps a lot of work as user stories, and a story says what a
    volunteer is to do just as a task does. It is not part of anything, so it
    has no story to name; the board writes the day it was finished as
    `finish_date`, where a task has `finished_date`. A field the board sends
    that is not one of these is dropped."""
    if not isinstance(raw, dict):
        raise ValueError("a story is not an object")
    status = raw.get("status_extra_info")
    status = status if isinstance(status, dict) else {}
    assignee = raw.get("assigned_to_extra_info")
    assignee = assignee if isinstance(assignee, dict) else {}
    project = raw.get("project_extra_info")
    project = project if isinstance(project, dict) else {}
    name = _text(assignee.get("full_name_display"))
    ref = raw.get("ref")
    return {
        "ref": ref if isinstance(ref, int) else None,
        "title": _text(raw.get("subject")),
        "status": _text(status.get("name")),
        "is_closed": bool(status.get("is_closed")),
        "finished_date": _text(raw.get("finish_date")),
        "assignee": {"name": name, "initials": _initials(name)},
        "tags": _tags(raw.get("tags")),
        "story_ref": None,
        "story_subject": "",
        "project_slug": _text(project.get("slug")),
        "project_name": _text(project.get("name")),
        "modified_date": _text(raw.get("modified_date")),
        "kind": "story",
    }


def _page(url, budget=None):
    """One page of tasks, and the address of the next page.

    The board answers with the tasks and a header naming the next page. The
    header is absent when the last page has been read."""
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with whole_answer(), urllib.request.urlopen(req, timeout=_timeout(budget)) as r:
        data = json.load(r)
        next_url = r.headers.get("X-Pagination-Next")
    if not isinstance(data, list):
        raise ValueError("the task endpoint did not answer a list")
    return data, (next_url or "").strip()


def _detail(kind, item_id, budget=None):
    """One task or story as the board describes it, or nothing.

    The list of a project's items carries no description: the board keeps that
    on the item itself. This reads it there. A board that cannot be reached, or
    answers something we cannot read, leaves the description empty — the card
    shows the board's own facts instead, and never breaks. The words are never
    written to the log."""
    if not isinstance(item_id, int) or isinstance(item_id, bool):
        return {}
    path = STORIES_PATH if kind == "story" else TASKS_PATH
    try:
        req = urllib.request.Request(
            f"{_base()}{path}/{item_id}", headers={"Accept": "application/json"})
        with whole_answer(), urllib.request.urlopen(req, timeout=_timeout(budget)) as r:
            data = json.load(r)
    except (OSError, ValueError, KeyError) as error:
        log.warning("board %s detail read failed: %s", kind, error)
        return {}
    return data if isinstance(data, dict) else {}


def _pages(url, budget=None):
    """Every raw row of a list, following the pages.

    A board that points at the same page twice would loop for ever, so a page
    already read stops the loop."""
    rows = []
    seen = set()
    while url:
        if url in seen:
            break
        seen.add(url)
        data, url = _page(url, budget)
        rows.extend(data)
    return rows


def _wanted(raw, row, project_id, tag):
    """Whether a row of the board is one this app shows.

    The board's own filters are not trusted: it ignores some (a list of
    projects) and a mistake in one would show a project this app was never
    told to read. So each row is held to what decides it: it belongs to the
    project that was asked for, it carries the tag when there is one, and it is
    not closed. Anything else is left out without a word."""
    project = raw.get("project")
    if isinstance(project, bool) or project != project_id:
        return False
    if tag and tag.lower() not in {name.lower() for name in row["tags"]}:
        return False
    return not (row["is_closed"] or raw.get("is_closed") is True)


def _read_items(path, make, project_id, tag, budget=None):
    """The open items of one project from one list of the board, those that
    carry the tag when there is a tag.

    The board's own id of each row rides along, as `_id`, until the row's
    description has been read; a task's story rides along as `_story`, until
    the smallest unit has been chosen."""
    params = {"project": project_id, "page_size": PAGE_SIZE}
    if tag:
        params["tags"] = tag
    query = urllib.parse.urlencode(params)
    rows = []
    for raw in _pages(f"{_base()}{path}?{query}", budget):
        row = make(raw)
        if not _wanted(raw, row, project_id, tag):
            continue
        row["_id"] = raw.get("id") if isinstance(raw.get("id"), int) else None
        row["_story"] = raw.get("user_story") if isinstance(raw.get("user_story"), int) else None
        rows.append(row)
    return rows


def _read_project(project_id, tag, budget=None):
    """The work of one project that a volunteer is to do: its open tasks and
    its open user stories, narrowed by the tag when there is one.

    The smallest unit is shown. A story with at least one such task is
    replaced by its tasks, which carry the story's title as context; a story
    with none is shown itself. A project is read whole or not at all: raises
    when the board is unreachable, answers something we cannot read, or
    answers a shape we did not expect."""
    tasks = _read_items(TASKS_PATH, _task, project_id, tag, budget)
    stories = _read_items(STORIES_PATH, _story, project_id, tag, budget)
    split = {task["_story"] for task in tasks if task["_story"] is not None}
    return tasks + [story for story in stories if story["_id"] not in split]


def _words(row, number, budget=None):
    """An item's description as plain text: held from the last read when the item has
    not changed since, else read. One that could not be read is not held. There is one
    entry for an item, so the words of a change take the place of the ones before it.
    `number` is the board's own id for the item, which its address takes."""
    key = f"volkit:board:words:{_base()}:{item_id(row)}"
    changed = row.get("modified_date")
    held = cache.get(key) if changed else None
    if held and held["changed"] == changed:
        return held["words"]
    if budget is not None and budget.expired():
        return ""
    detail = _detail(row.get("kind"), number, budget)
    words = _plain(detail.get("description") or detail.get("description_html"))
    if detail and changed:
        cache.set(key, {"changed": changed, "words": words}, WORDS_SECONDS)
    return words


def _describe(rows, budget=None):
    """Each row's own words, read from the item itself.

    The list of a project's tasks carries no description: the board keeps that
    on the task. At most MAX_DETAILS are read, the newest first, so a slow
    board cannot stretch the page; a row past the cap, or one whose
    description cannot be read, is still shown, and says less. When the read's
    time has run out, the rest are not read at all. An item that has not changed
    since its words were read is not read again (`_words`)."""
    for number, row in enumerate(rows):
        item_id = row.pop("_id", None)
        row.pop("_story", None)
        row["description"] = _words(row, item_id, budget) if number < MAX_DETAILS else ""
        row["url"] = item_url(row)
    return rows


def _newest_first(rows):
    """The newest change first. The sort is stable: rows changed at the same
    moment keep the order they were read in."""
    return sorted(rows, key=lambda row: row.get("modified_date") or "", reverse=True)


def _one_of_each(rows):
    """Each item once.

    A board that answers with the same page twice would show an item twice. A
    project's number for an item, and whether it is a task or a story, are what
    tell two rows apart: the two are kept as separate counters here."""
    rows = [row for row in rows if row.get("ref") is not None]
    unique = {}
    for row in rows:
        unique.setdefault((row.get("project_slug"), row.get("kind"), row["ref"]), row)
    return list(unique.values())


def _ids_without_asking(entries):
    """The numbers of all the configured projects when every one is known with
    no request, else None."""
    ids = [_known_id(entry) for entry in entries]
    return None if None in ids else ids


def _complete_key(ids, tag):
    return f"volkit:board:tasks:{_base()}:{','.join(str(i) for i in sorted(set(ids)))}:{tag.lower()}"


def board_down():
    """Whether the last read of the board was not whole: down, slow or unreadable.
    Asked after `board_tasks()`; it asks the board nothing."""
    entries = projects()
    if not settings.VOLKIT_TASK_BOARD_URL or not entries:
        return False
    return cache.get(_partial_key(entries, _tag())) is not None


def _partial_key(entries, tag):
    return f"volkit:board:partial:{_base()}:{','.join(sorted(set(entries)))}:{tag.lower()}"


def board_tasks():
    """The board's tasks, as this app shows them. An empty list when there are
    none, or when the board cannot be read.

    Each allowed project is read on its own, so one that fails does not blank
    the others: it is left out and logged. The whole read has READ_BUDGET
    seconds; when they run out, the projects not yet read are not read, the
    descriptions not yet read are left empty, and the answer is incomplete.

    A complete answer is kept for CACHE_SECONDS, under the sorted project ids
    and the tag. An incomplete one (a project failed, or time ran out), and an
    empty one because the board failed, is kept for INCOMPLETE_SECONDS under the
    configured entries as they were written and the tag, so it works when a
    slug could not be resolved. The complete answer is looked for first, then
    the incomplete one; a hit asks the board nothing. Every failure of the board
    is an empty list for that project: unset, unreachable, slow, or answering
    something we cannot read. A mistake in our own code is not swallowed: it is
    raised, not hidden as a missing board."""
    entries = projects()
    tag = _tag()
    if not settings.VOLKIT_TASK_BOARD_URL or not entries:
        return []
    partial_key = _partial_key(entries, tag)
    known = _ids_without_asking(entries)
    if known is not None:
        cached = cache.get(_complete_key(known, tag))
        if cached is not None:
            return cached
    cached = cache.get(partial_key)
    if cached is not None:
        return cached
    try:
        return _within(READ_BUDGET + 1, lambda: _read_board(entries, tag, known, partial_key))
    except TimeoutError:
        # The board did not answer at all, not even to say no: the lookup of its
        # name, or a connection, is hanging. Say so once, and do not ask again
        # for a while.
        log.warning("board read did not answer in time")
        cache.set(partial_key, [], INCOMPLETE_SECONDS)
        return []


def _read_board(entries, tag, known, partial_key):
    """One whole read of the board, for `board_tasks()`: the projects, their
    tasks and stories, the descriptions. It keeps its answer in the cache."""
    budget = Budget()
    complete = True
    ids = []
    for entry in entries:
        if budget.expired():
            break
        try:
            project_id = _project_id(entry, budget)
        except (OSError, ValueError, KeyError) as error:
            log.warning("board read failed for project %r: %s", entry, error)
            complete = False
            continue
        if project_id not in ids:
            ids.append(project_id)
    if complete and known is None and not budget.spent:
        cached = cache.get(_complete_key(ids, tag))
        if cached is not None:
            return cached
    rows = []
    for project_id in ids:
        if budget.expired():
            break
        try:
            rows.extend(_read_project(project_id, tag, budget))
        except (OSError, ValueError, KeyError) as error:
            log.warning("board read failed for project %r: %s", project_id, error)
            complete = False
    rows = _describe(_newest_first(_one_of_each(rows)), budget)
    if budget.spent:
        log.warning("board read ran out of time")
    if complete and not budget.spent:
        cache.set(_complete_key(ids, tag), rows, CACHE_SECONDS)
        cache.delete(partial_key)
    else:
        cache.set(partial_key, rows, INCOMPLETE_SECONDS)
    return rows


def parse_item(item_id):
    """The project slug, kind and number in a row id, or None when it is not a row id."""
    match = ITEM_ID.match(item_id) if isinstance(item_id, str) else None
    return (match.group(1), match.group(2), int(match.group(3))) if match else None


def item_allowed(item_id):
    """Whether a row id names an item of a project this app reads.

    The board is read for the projects in the setting and for no other. A slug in
    the setting is matched as written; when the setting holds ids, the slug is
    looked up (kept an hour) and compared with them. Unset board: nothing is allowed."""
    parsed = parse_item(item_id)
    entries = projects()
    if parsed is None or not settings.VOLKIT_TASK_BOARD_URL or not entries:
        return False
    slug = parsed[0]
    if slug in entries:
        return True
    ids = {int(entry) for entry in entries if entry.isascii() and entry.isdigit()}
    if not ids:
        return False
    try:
        return _within(TIMEOUT + 1, lambda: _project_id(slug, Budget(TIMEOUT))) in ids
    except (OSError, ValueError, KeyError) as error:
        log.warning("board project lookup failed for %r: %s", slug, error)
        return False


def board_item(item_id):
    """One item as the board says it is right now, or None when that cannot be said.

    A fresh read, never cached, of that one item: no credentials, at most TIMEOUT
    seconds in all, the answer projected to the title and whether it is closed (the
    description is never read or logged). It is held to what was asked: the answer
    must be the same project, number and kind, or it is not trusted. None covers
    every doubt: the board unset or down, slow, 404, an unreadable answer, a project
    that is not read here. A caller never awards on None.

    Closed is `is_closed` true, or the status's own `is_closed` true; anything else,
    including a missing field, is not closed."""
    if not item_allowed(item_id):
        return None
    slug, kind, ref = parse_item(item_id)
    budget = Budget(TIMEOUT)

    def fetch():
        project_id = _project_id(slug, budget)
        query = urllib.parse.urlencode({"ref": ref, "project": project_id})
        req = urllib.request.Request(
            f"{_base()}{BY_REF_PATHS[kind]}?{query}", headers={"Accept": "application/json"})
        with whole_answer(), urllib.request.urlopen(req, timeout=budget.timeout()) as r:
            return project_id, json.load(r)

    try:
        project_id, data = _within(TIMEOUT + 1, fetch)
    except (OSError, ValueError, KeyError) as error:
        log.warning("board %s read failed: %s", kind, error)
        return None
    if not isinstance(data, dict):
        return None
    got_ref, got_project = data.get("ref"), data.get("project")
    if (isinstance(got_ref, bool) or got_ref != ref
            or isinstance(got_project, bool) or got_project != project_id):
        return None
    status = data.get("status_extra_info")
    status = status if isinstance(status, dict) else {}
    return {
        "title": _text(data.get("subject")),
        "is_closed": data.get("is_closed") is True or status.get("is_closed") is True,
    }
