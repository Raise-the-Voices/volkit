"""The task board's tasks, as this app shows them.

The board holds the tasks a volunteer is given: Taiga keeps the record, and
this reads it and shows what it says. It is a read and nothing else. A task on
the board is created, changed, claimed and finished on the board; this app
never writes to it, and it keeps no copy of its own.

The projection is strict: the row is built key by key, so a field the board
sends that was not expected is dropped rather than passed on. The board
unset, down, slow, or answering something we cannot read: there are no tasks,
and the card shows only this app's own list. It never raises.

A row is not a task of this app's own. It has no page here, no claim and no
completion: those belong to the board, and the row says so by carrying the
board's own address. This app's own list is for the extra, urgent task that
the board does not carry.
"""

import html
import json
import logging
import re
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

TIMEOUT = 5
CACHE_SECONDS = 60  # a task changes now and then; a minute is soon enough
TASKS_PATH = "/api/v1/tasks"
PAGE_SIZE = 100
BY_SLUG_PATH = "/api/v1/projects/by_slug"
PROJECT_ID_SECONDS = 3600  # a project's id does not change; an hour is plenty

# The board's description is HTML: a paragraph or two, with the odd link in it.
# The card shows the words, not the markup, so the tags come off and the
# entities are read as the characters they stand for.
_BLOCKS = re.compile(r"</\s*(?:p|div|li|h[1-6])\s*>", re.IGNORECASE)
_BREAKS = re.compile(r"<\s*br\s*/?\s*>", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")


def _base():
    """The task board's address, without a trailing slash."""
    return settings.VOLKIT_TASK_BOARD_URL.rstrip("/")


def _web_base():
    """Where the board's own pages are: the address a browser follows.

    The board's API and its pages are two addresses. The setting for the pages
    is the one that is right; without it, the API's address is the best there
    is, so a task still has a link."""
    web = settings.VOLKIT_TASK_BOARD_WEB_URL.strip().rstrip("/")
    return web or _base()


def task_url(task):
    """Where the board's own page for a task is.

    The board holds the task, so the row points there: the work is done where
    the task lives. A task without a project or a number has no page, and the
    row says nothing rather than pointing at the board's front door."""
    slug = task.get("project_slug") or ""
    ref = task.get("ref")
    if not slug or not isinstance(ref, int):
        return ""
    return f"{_web_base()}/project/{slug}/task/{ref}"


def _project():
    """The project whose tasks are read: its id or its slug, as it is set. It
    is read as an id: a slug is looked up first (see _project_id)."""
    return settings.VOLKIT_TASK_BOARD_PROJECT.strip()


def _project_id(entry):
    """The board's own number for a project, given as an id or as a slug.

    The board answers a project given as a slug with an error (400) on its
    task list, so a slug is looked up once and its id is kept for an hour. An
    id is used as it is, with no request. The lookup sends no credentials: the
    board answers it for a public project. A lookup that failed is not kept:
    the board may be up next time. Raises ValueError, OSError or KeyError when
    the board cannot say."""
    entry = str(entry).strip()
    if entry.isascii() and entry.isdigit():
        return int(entry)
    quoted = urllib.parse.quote(entry, safe="")
    key = f"volkit:board:project-id:{_base()}:{quoted}"
    cached = cache.get(key)
    if isinstance(cached, int) and not isinstance(cached, bool):
        return cached
    req = urllib.request.Request(
        f"{_base()}{BY_SLUG_PATH}?slug={quoted}", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        data = json.load(r)
    found = data.get("id") if isinstance(data, dict) else None
    if not isinstance(found, int) or isinstance(found, bool):
        raise ValueError("the board did not answer a project with a number")
    cache.set(key, found, PROJECT_ID_SECONDS)
    return found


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
        "modified_date": _text(raw.get("modified_date")),
    }


def _page(url):
    """One page of tasks, and the address of the next page.

    The board answers with the tasks and a header naming the next page. The
    header is absent when the last page has been read."""
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        data = json.load(r)
        next_url = r.headers.get("X-Pagination-Next")
    if not isinstance(data, list):
        raise ValueError("the task endpoint did not answer a list")
    return data, (next_url or "").strip()


def _detail(task_id):
    """One task as the board describes it, or nothing.

    The list of a project's tasks carries no description: the board keeps that
    on the task itself. This reads it there. A board that cannot be reached, or
    answers something we cannot read, leaves the description empty — the card
    shows the board's own facts instead, and never breaks."""
    if not isinstance(task_id, int):
        return {}
    try:
        req = urllib.request.Request(
            f"{_base()}{TASKS_PATH}/{task_id}", headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = json.load(r)
    except (OSError, ValueError, KeyError) as error:
        log.warning("board task detail read failed: %s", error)
        return {}
    return data if isinstance(data, dict) else {}


def _read(project):
    """Every task of the project, read from the board.

    Raises when the board is unreachable, answers something we cannot read, or
    answers a shape we did not expect."""
    query = urllib.parse.urlencode({"project": project, "page_size": PAGE_SIZE})
    url = f"{_base()}{TASKS_PATH}?{query}"
    rows = []
    seen = set()
    while url:
        # A board that points at the same page twice would loop for ever.
        if url in seen:
            break
        seen.add(url)
        data, url = _page(url)
        for raw in data:
            row = _task(raw)
            # The board's own id is not shown, but it is where the task's own
            # page is read from, so it rides along until it has been read.
            row["_id"] = raw.get("id") if isinstance(raw.get("id"), int) else None
            rows.append(row)
    rows = _one_of_each(rows)
    # The list of a project's tasks carries no description: the board keeps
    # that on the task itself, so each one is read there. A task whose
    # description cannot be read is still shown; it just says less.
    for row in rows:
        detail = _detail(row.pop("_id", None))
        row["description"] = _plain(detail.get("description") or detail.get("description_html"))
        row["url"] = task_url(row)
    return rows


def _one_of_each(rows):
    """Each task once.

    A board that answers with the same page twice would show a task twice. The
    board's own number of a task is what tells two rows apart."""
    rows = [row for row in rows if row.get("ref") is not None]
    unique = {}
    for row in rows:
        unique.setdefault((row.get("project_slug"), row["ref"]), row)
    return list(unique.values())


def board_tasks():
    """The board's tasks, as this app shows them. An empty list when there are
    none, or when the board cannot be read.

    Every failure of the board is the empty list: unset, unreachable, slow, or
    answering something we cannot read. The card then shows only this app's
    own list, and it never shows a broken card. A mistake in our own code is
    not swallowed: it is raised, not hidden as a missing board."""
    project = _project()
    if not settings.VOLKIT_TASK_BOARD_URL or not project:
        return []
    key = f"volkit:board:tasks:{_base()}:{project}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    try:
        rows = _read(_project_id(project))
    except (OSError, ValueError, KeyError) as error:
        log.warning("board task read failed: %s", error)
        return []
    cache.set(key, rows, CACHE_SECONDS)
    return rows
