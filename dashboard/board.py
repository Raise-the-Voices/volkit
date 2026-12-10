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

import json
import logging
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

TIMEOUT = 5
CACHE_SECONDS = 60  # a task changes now and then; a minute is soon enough
TASKS_PATH = "/api/v1/tasks"
PAGE_SIZE = 100


def _base():
    """The task board's address, without a trailing slash."""
    return settings.VOLKIT_TASK_BOARD_URL.rstrip("/")


def _project():
    """The project whose tasks are read: its id or its slug, as it is set."""
    return settings.VOLKIT_TASK_BOARD_PROJECT.strip()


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
            rows.append(_task(raw))
    return _one_of_each(rows)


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
        rows = _read(project)
    except (OSError, ValueError, KeyError) as error:
        log.warning("board task read failed: %s", error)
        return []
    cache.set(key, rows, CACHE_SECONDS)
    return rows
