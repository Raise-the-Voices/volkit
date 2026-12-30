"""The task board's tasks: the read behind the card, and what the card makes
of them.

The board is Taiga. It holds the tasks; this app reads them and shows what
they say. The read is a read and nothing else: no write, no copy kept here.
"""

import json
import urllib.error
from unittest import mock

import pytest
from django.core.cache import cache
from django.test import override_settings

from dashboard import board

BOARD_URL = "https://tasks.example"


@pytest.fixture(autouse=True)
def a_clean_cache():
    """The board's answer is kept for a minute, and the cache lives between
    tests, so it is emptied before each one."""
    cache.clear()
    yield
    cache.clear()


def a_task(**over):
    """A task, as the board sends it.

    This is the shape the board answers with: the fields a task carries, and
    the noise around them."""
    task = {
        "id": 8,
        "ref": 4,
        "project": 6,
        "subject": "confirm with Jihad",
        "description": "",
        "status": 16,
        "status_extra_info": {"name": "New", "color": "#70728F", "is_closed": False},
        "assigned_to": None,
        "assigned_to_extra_info": None,
        "owner": 11,
        "owner_extra_info": {"username": "golda", "full_name_display": "Golda",
                             "photo": None, "big_photo": None,
                             "gravatar_id": "abc", "id": 11},
        "tags": [["volunteer", "#70728F"]],
        "user_story": 1,
        "user_story_extra_info": {"id": 1, "ref": 1, "subject": "Create cal event",
                                  "epics": None},
        "project_extra_info": {"name": "Sudan", "slug": "sudan", "id": 6},
        "created_date": "2026-05-17T14:49:30.354Z",
        "modified_date": "2026-05-17T20:50:08.929Z",
        "finished_date": None,
        "is_closed": False,
        "is_iocaine": False,
        "external_reference": None,
        "version": 2,
        "watchers": [],
        "total_comments": 0,
    }
    task.update(over)
    return task


class FakeResponse:
    """What urllib gives back: the body, and the headers."""

    def __init__(self, body, headers=None):
        self._body = body
        self.headers = headers or {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def answering(pages, detail=None, slugs=None, stories=None, story_detail=None):
    """The board's answer: a list of (body, headers) per page read.

    The list of a project's tasks and the task itself are two reads, so the
    calls are counted apart: `calls` holds the list reads, and `details` the
    reads of a task's own page. `detail` is what a task's own page answers
    with; it is empty by default, the way a task with no description answers.
    `slugs` maps a slug to the board's answer for it: a project looked up by
    its slug is a third kind of read, counted apart in `lookups`. The board's
    user stories are the same two reads again: `stories` is their pages (none
    by default), counted in `story_calls`, and `story_details` holds the reads
    of a story's own page, which answers `story_detail`."""
    calls = []
    details = []
    lookups = []
    story_calls = []
    story_details = []

    def _open(req, timeout=None):
        url = req.full_url
        if "/api/v1/projects/by_slug" in url:
            lookups.append(req)
            answer = (slugs or {}).get(url.split("slug=", 1)[1])
            if answer is None:
                raise urllib.error.HTTPError(url, 404, "not found", {}, None)
            return FakeResponse(json.dumps(answer).encode(), {})
        if "/api/v1/userstories/" in url:
            story_details.append(url)
            return FakeResponse(json.dumps(story_detail or {"description": ""}).encode(), {})
        if "/api/v1/userstories?" in url:
            story_calls.append(url)
            body, headers = (stories or [([], {})])[min(len(story_calls) - 1, len(stories or [1]) - 1)]
            return FakeResponse(json.dumps(body).encode(), headers)
        if "/api/v1/tasks/" in url:
            details.append(url)
            return FakeResponse(json.dumps(detail or {"description": ""}).encode(), {})
        calls.append(url)
        body, headers = pages[min(len(calls) - 1, len(pages) - 1)]
        return FakeResponse(json.dumps(body).encode(), headers)

    _open.calls = calls
    _open.details = details
    _open.lookups = lookups
    _open.story_calls = story_calls
    _open.story_details = story_details
    return _open, calls


# --- the read ---------------------------------------------------------------

@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_the_tasks_of_the_project_are_read():
    opener, calls = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert len(rows) == 1
    assert rows[0]["title"] == "confirm with Jihad"
    assert calls[0].startswith(f"{BOARD_URL}/api/v1/tasks?")
    assert "project=6" in calls[0]


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_the_next_page_is_followed():
    """The board answers with the tasks and a header naming the next page. The
    header is absent on the last page."""
    first = {"X-Pagination-Next": f"{BOARD_URL}/api/v1/tasks?project=6&page=2"}
    opener, calls = answering([
        ([a_task(ref=4)], first),
        ([a_task(ref=5)], {}),
    ])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert [row["ref"] for row in rows] == [4, 5]
    assert len(calls) == 2
    assert "page=2" in calls[1]


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_board_that_points_at_the_same_page_twice_stops():
    """A board that names the same page again would be read for ever. It is
    read twice, and the task it holds is shown once."""
    stuck = {"X-Pagination-Next": f"{BOARD_URL}/api/v1/tasks?project=6&page=2"}
    opener, calls = answering([([a_task()], stuck)])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert len(rows) == 1
    assert len(calls) == 2


# --- the projection ---------------------------------------------------------

@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_the_task_carries_what_the_card_shows():
    opener, _ = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert row["ref"] == 4
    assert row["title"] == "confirm with Jihad"
    assert row["status"] == "New"
    assert row["is_closed"] is False
    assert row["finished_date"] == ""
    assert row["project_slug"] == "sudan"
    assert row["story_ref"] == 1
    assert row["story_subject"] == "Create cal event"
    assert row["modified_date"] == "2026-05-17T20:50:08.929Z"


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_only_the_fields_the_card_shows_are_kept():
    """A field the board sends that was not expected is dropped, not passed
    on: no email, no owner, no colour, no internal id."""
    opener, _ = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert set(row) == {
        "ref", "title", "status", "is_closed", "finished_date", "assignee",
        "tags", "story_ref", "story_subject", "project_slug", "modified_date",
        "description", "url", "kind", "project_name",
    }
    assert "email" not in str(row)
    assert "owner" not in row
    assert "id" not in row


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_the_assignee_is_a_name_and_the_letters_on_a_badge():
    task = a_task(assigned_to=11, assigned_to_extra_info={
        "username": "aya", "full_name_display": "Aya Ahmad", "photo": None,
        "big_photo": None, "gravatar_id": "abc", "id": 11,
    })
    opener, _ = answering([([task], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert row["assignee"] == {"name": "Aya Ahmad", "initials": "AA"}


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_task_nobody_has_carries_no_name():
    opener, _ = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert row["assignee"] == {"name": "", "initials": ""}


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_the_tags_are_their_names():
    """The board sends each tag with its colour, as a pair. The colour is the
    board's business; this app shows the name."""
    task = a_task(tags=[["volunteer", None], ["writing", "#ff0000"], ["urgent", None]])
    opener, _ = answering([([task], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert row["tags"] == ["volunteer", "writing", "urgent"]


# --- the description ---------------------------------------------------------

@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_the_description_is_read_from_the_task_itself():
    """The list of a project's tasks carries no description: the board keeps
    that on the task. It is read there, so the card can show the task's own
    words."""
    opener, calls = answering([([a_task()], {})], detail={
        "description": "Ask the team what is needed, and write it down.",
    })
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert row["description"] == "Ask the team what is needed, and write it down."


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_the_task_itself_is_read_once_per_task():
    opener, calls = answering([([a_task(ref=4), a_task(ref=5)], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert len(rows) == 2
    assert len(opener.details) == 2
    assert opener.details[0].endswith("/api/v1/tasks/8")


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_task_with_no_description_shows_the_board_s_own_facts():
    """A task with nothing written about it is still shown; it just says
    less."""
    opener, _ = answering([([a_task()], {})], detail={"description": ""})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert row["description"] == ""
    assert row["title"] == "confirm with Jihad"


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_task_that_cannot_be_read_is_still_shown():
    """The board is read twice: once for the list, once for the task. A board
    that answers the second read badly leaves the description empty; the card
    is not broken."""
    calls = []

    def _open(req, timeout=None):
        url = req.full_url
        if "/api/v1/tasks/" in url:
            raise OSError("no route to host")
        if "/userstories" in url:
            return FakeResponse(b"[]", {})
        calls.append(url)
        return FakeResponse(json.dumps([a_task()]).encode(), {})

    with mock.patch.object(board.urllib.request, "urlopen", _open):
        row = board.board_tasks()[0]
    assert row["description"] == ""
    assert row["title"] == "confirm with Jihad"


# --- the description as words ------------------------------------------------

def test_the_markup_is_read_as_words():
    """The board writes its description as HTML. The card shows words."""
    assert board._plain("<p>Find out what is known.</p>") == "Find out what is known."


def test_the_paragraphs_become_line_breaks():
    assert board._plain("<p>One.</p><p>Two.</p>") == "One.\nTwo."


def test_a_line_break_becomes_a_line_break():
    assert board._plain("One<br>Two") == "One\nTwo"


def test_the_entities_are_read_as_the_characters_they_stand_for():
    assert board._plain("<p>Khalid &amp; Amina &mdash; in Sudan</p>") == \
        "Khalid & Amina — in Sudan"


def test_a_list_becomes_lines():
    assert board._plain("<ul><li>One</li><li>Two</li></ul>") == "One\nTwo"


def test_a_description_that_is_nothing_is_nothing():
    assert board._plain("") == ""
    assert board._plain(None) == ""
    assert board._plain(42) == ""


def test_the_lines_are_trimmed_and_the_empty_ones_left_out():
    assert board._plain("<p>  One.  </p>\n\n<p>  </p>\n<p>Two.</p>") == "One.\nTwo."


# --- the item's own page ------------------------------------------------------

def a_row(**over):
    row = {"kind": "task", "project_slug": "sudan", "ref": 4}
    row.update(over)
    return row


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_WEB_URL="")
def test_no_kind_has_a_page_of_its_own_today_so_no_row_has_a_link():
    """The board's front end keeps the project in the browser and not in the
    address, has no page for a task, and opens a story for whichever project
    the viewer has chosen. A link there can open the wrong item, so none is
    given."""
    assert board.ITEM_PAGES == {"task": None, "story": None}
    assert board.item_url(a_row(kind="task")) == ""
    assert board.item_url(a_row(kind="story")) == ""


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", VOLKIT_TASK_BOARD_URL=BOARD_URL,
                   VOLKIT_TASK_BOARD_TAG="volunteer")
def test_a_row_read_from_the_board_has_no_link_today():
    opener, _ = answering([([a_task()], {})], stories=[([a_story(id=22, ref=2)], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert {row["kind"] for row in rows} == {"task", "story"}
    assert [row["url"] for row in rows] == ["", ""]


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL,
                   VOLKIT_TASK_BOARD_WEB_URL="https://tasks.example/")
def test_a_kind_with_a_page_links_to_it_and_a_kind_without_does_not():
    """One kind proven, the other not: only the proven one is linked."""
    pages = {"task": None, "story": "/project/{slug}/us/{ref}"}
    with mock.patch.dict(board.ITEM_PAGES, pages):
        assert board.item_url(a_row(kind="story")) == "https://tasks.example/project/sudan/us/4"
        assert board.item_url(a_row(kind="task")) == ""


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_WEB_URL="")
def test_both_kinds_with_a_page_link_to_it_from_the_api_s_address_without_the_pages_one():
    pages = {"task": "/project/{slug}/task/{ref}", "story": "/project/{slug}/us/{ref}"}
    with mock.patch.dict(board.ITEM_PAGES, pages):
        assert board.item_url(a_row(kind="task")) == f"{BOARD_URL}/project/sudan/task/4"
        assert board.item_url(a_row(kind="story")) == f"{BOARD_URL}/project/sudan/us/4"


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_WEB_URL="")
def test_a_row_with_nowhere_to_point_says_nothing():
    """A row without a project or a number, or of a kind we do not know, has no
    link, whatever the pages are."""
    pages = {"task": "/project/{slug}/task/{ref}", "story": "/project/{slug}/us/{ref}"}
    with mock.patch.dict(board.ITEM_PAGES, pages):
        assert board.item_url(a_row(ref=None)) == ""
        assert board.item_url(a_row(ref=True)) == ""
        assert board.item_url(a_row(project_slug="")) == ""
        assert board.item_url(a_row(kind="issue")) == ""
        assert board.item_url({}) == ""


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_WEB_URL="")
def test_a_slug_is_quoted_in_a_link():
    with mock.patch.dict(board.ITEM_PAGES, {"task": "/project/{slug}/task/{ref}"}):
        assert board.item_url(a_row(project_slug="a b/c")) == f"{BOARD_URL}/project/a%20b%2Fc/task/4"


# --- the cache --------------------------------------------------------------

@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_the_tasks_are_read_once_and_kept():
    """The board is read over the network and its answer is kept for a minute,
    so one person reading the card does not read the board again."""
    opener, calls = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        first = board.board_tasks()
        second = board.board_tasks()
    assert first == second
    assert len(calls) == 1


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_the_answer_of_another_project_is_not_mixed_in():
    """The cache keeps one project's tasks apart from another's."""
    opener, calls = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        board.board_tasks()
    opener, calls = answering([([a_task(project=9)], {})])
    with override_settings(VOLKIT_TASK_BOARD_PROJECT="9"):
        with mock.patch.object(board.urllib.request, "urlopen", opener):
            board.board_tasks()
    assert len(calls) == 1
    assert "project=9" in calls[0]


# --- the failures -----------------------------------------------------------

@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_board_that_is_down_gives_no_tasks():
    with mock.patch.object(board.urllib.request, "urlopen",
                           side_effect=OSError("no route to host")):
        assert board.board_tasks() == []


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_board_that_answers_something_we_cannot_read_gives_no_tasks():
    opener, _ = answering([({"not": "a list"}, {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert board.board_tasks() == []


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_board_that_answers_broken_json_gives_no_tasks():
    def _open(req, timeout=None):
        return FakeResponse(b"{not json", {})

    with mock.patch.object(board.urllib.request, "urlopen", _open):
        assert board.board_tasks() == []


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_task_that_is_not_an_object_gives_no_tasks():
    opener, _ = answering([(["not a task"], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert board.board_tasks() == []


@override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_TASK_BOARD_PROJECT="6")
def test_no_board_gives_no_tasks():
    """The board unset means the board is not read: there is nothing to show,
    and it is not an error."""
    assert board.board_tasks() == []


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="")
def test_no_project_gives_no_tasks():
    """Which project is read is a setting. Unset, nothing is read."""
    assert board.board_tasks() == []




# --- a project given by its slug ----------------------------------------------

@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="sudan")
def test_a_project_given_by_its_slug_is_looked_up_and_read_by_its_number():
    """The board answers a project given as a slug on its task list with an
    error, so the slug is turned into the project's number first."""
    opener, calls = answering([([a_task()], {})], slugs={"sudan": {"id": 6}})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert len(rows) == 1
    assert len(opener.lookups) == 1
    assert opener.lookups[0].full_url == f"{BOARD_URL}/api/v1/projects/by_slug?slug=sudan"
    assert "project=6&" in calls[0]
    assert "project=sudan" not in calls[0]


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_project_given_by_its_number_is_not_looked_up():
    opener, _ = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        board.board_tasks()
    assert opener.lookups == []


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL)
def test_the_number_of_a_slug_is_kept_for_an_hour():
    opener, _ = answering([([], {})], slugs={"sudan": {"id": 6}})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert board._project_id("sudan") == 6
        assert board._project_id("sudan") == 6
    assert len(opener.lookups) == 1
    assert board.PROJECT_ID_SECONDS == 3600


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL)
def test_a_slug_that_failed_is_looked_up_again():
    """A lookup that failed is not kept: the board may be up next time."""
    opener, _ = answering([([], {})], slugs={})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        with pytest.raises(OSError):
            board._project_id("sudan")
    opener, _ = answering([([], {})], slugs={"sudan": {"id": 6}})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert board._project_id("sudan") == 6


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL)
def test_a_slug_is_quoted_in_the_request_and_in_the_key():
    opener, _ = answering([([], {})], slugs={"a%20b%2Fc": {"id": 3}})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert board._project_id("a b/c") == 3
    assert opener.lookups[0].full_url.endswith("?slug=a%20b%2Fc")


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL)
@pytest.mark.parametrize("answer", [{"id": "6"}, {"id": True}, {"id": None}, {}, [6], "6"])
def test_a_project_whose_number_is_not_a_number_is_refused(answer):
    opener, _ = answering([([], {})], slugs={"sudan": answer})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        with pytest.raises(ValueError):
            board._project_id("sudan")


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="nowhere")
def test_a_slug_the_board_does_not_know_gives_no_tasks():
    opener, calls = answering([([a_task()], {})], slugs={})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert board.board_tasks() == []
    assert calls == []


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="sudan")
def test_a_slug_lookup_sends_no_credentials():
    opener, _ = answering([([a_task()], {})], slugs={"sudan": {"id": 6}})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        board.board_tasks()
    assert not {k.lower() for k in opener.lookups[0].headers} & {"authorization", "x-volkit-token"}


# --- the projects, the tag, and what is trusted ----------------------------------

SETTINGS = dict(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_TAG="volunteer")


def keyed(opener):
    """The task-list reads, as (project, tags) pairs read from their query."""
    import urllib.parse
    found = []
    for url in opener.calls:
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        found.append((query["project"][0], query["tags"][0]))
    return found


@pytest.mark.parametrize("given, expected", [
    ("6", ["6"]),
    ("6,8,10", ["6", "8", "10"]),
    ("sudan, 8 ,speaker-series", ["sudan", "8", "speaker-series"]),
    (" 6 ,, ,8,", ["6", "8"]),
    ("", []),
    (" , ", []),
])
def test_the_list_of_projects_is_read_from_the_setting(given, expected):
    with override_settings(VOLKIT_TASK_BOARD_PROJECT=given):
        assert board.projects() == expected


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8,10", **SETTINGS)
def test_each_project_is_read_on_its_own_with_its_own_number_and_the_tag():
    opener, calls = answering([([], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        board.board_tasks()
    opener.calls = calls
    assert keyed(opener) == [("6", "volunteer"), ("8", "volunteer"), ("10", "volunteer")]
    assert not any("project__in" in url for url in calls)


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,sudan", **SETTINGS)
def test_a_project_named_twice_is_read_once():
    opener, calls = answering([([], {})], slugs={"sudan": {"id": 6}})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        board.board_tasks()
    assert len(calls) == 1


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_row_of_another_project_is_left_out():
    """The board ignores a filter of its own now and then, and answers with
    the tasks of every project. A project that was not asked for is never
    shown."""
    stray = a_task(id=9, ref=9, project=9, project_extra_info={"name": "Gaza", "slug": "gaza", "id": 9})
    opener, _ = answering([([a_task(), stray], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert [row["project_slug"] for row in rows] == ["sudan"]
    assert len(opener.details) == 1


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_row_without_the_tag_is_left_out_even_if_the_board_sent_it():
    plain = a_task(id=9, ref=9, tags=[["writing", None]])
    none = a_task(id=10, ref=10, tags=None)
    opener, _ = answering([([a_task(), plain, none], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert [row["ref"] for row in rows] == [4]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **{**SETTINGS, "VOLKIT_TASK_BOARD_TAG": " Volunteer "})
def test_the_tag_is_compared_without_case_or_spaces():
    task = a_task(tags=[[" VOLUNTEER ", None]])
    opener, calls = answering([([task], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert len(board.board_tasks()) == 1
    assert "tags=Volunteer" in calls[0]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_closed_task_is_left_out():
    done = a_task(
        status_extra_info={"name": "Done", "color": "#70728F", "is_closed": True},
        is_closed=True, finished_date="2026-06-01T10:00:00.000Z")
    flagged = a_task(id=9, ref=9, is_closed=True)
    opener, _ = answering([([done, flagged, a_task(id=10, ref=10)], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert [row["ref"] for row in rows] == [10]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8", **SETTINGS)
def test_one_project_failing_does_not_blank_the_others(caplog):
    good = a_task()

    def _open(req, timeout=None):
        url = req.full_url
        if "project=8" in url:
            raise OSError("timed out")
        if "/userstories" in url:
            return FakeResponse(b"[]", {})
        if "/api/v1/tasks/" in url:
            return FakeResponse(json.dumps({"description": ""}).encode(), {})
        return FakeResponse(json.dumps([good]).encode(), {})

    with mock.patch.object(board.urllib.request, "urlopen", _open):
        with caplog.at_level("WARNING", logger="dashboard.board"):
            rows = board.board_tasks()
    assert [row["ref"] for row in rows] == [4]
    assert "board read failed for project 8: timed out" in caplog.text


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8", **SETTINGS)
def test_every_project_failing_gives_no_tasks():
    with mock.patch.object(board.urllib.request, "urlopen", side_effect=OSError("down")):
        assert board.board_tasks() == []


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,nowhere", **SETTINGS)
def test_a_slug_the_board_does_not_know_leaves_the_others(caplog):
    opener, _ = answering([([a_task()], {})], slugs={})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        with caplog.at_level("WARNING", logger="dashboard.board"):
            assert len(board.board_tasks()) == 1
    assert "board read failed for project 'nowhere'" in caplog.text


@override_settings(VOLKIT_TASK_BOARD_PROJECT="8,6", **SETTINGS)
def test_a_complete_answer_is_kept_for_a_minute_and_keyed_by_projects_and_tag():
    opener, calls = answering([([], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        board.board_tasks()
        board.board_tasks()
        assert len(calls) == 2  # one read per project, once
        with override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8"):
            board.board_tasks()  # the same projects in another order: the same answer
            assert len(calls) == 2
        with override_settings(VOLKIT_TASK_BOARD_TAG="other"):
            board.board_tasks()  # another tag: another answer
            assert len(calls) == 4
        with override_settings(VOLKIT_TASK_BOARD_PROJECT="6"):
            board.board_tasks()  # another set of projects: another answer
            assert len(calls) == 5
    assert board.CACHE_SECONDS == 60


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,sudan2", **SETTINGS)
def test_no_read_sends_credentials():
    seen = []

    def _open(req, timeout=None):
        seen.append({k.lower() for k in req.headers})
        if "by_slug" in req.full_url:
            return FakeResponse(json.dumps({"id": 6}).encode(), {})
        if "/userstories" in req.full_url:
            return FakeResponse(b"[]", {})
        if "/api/v1/tasks/" in req.full_url:
            return FakeResponse(json.dumps({"description": ""}).encode(), {})
        return FakeResponse(json.dumps([a_task()]).encode(), {})

    with mock.patch.object(board.urllib.request, "urlopen", _open):
        board.board_tasks()
    assert seen
    assert all(h <= {"accept"} for h in seen)


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_the_newest_change_comes_first():
    old = a_task(id=1, ref=1, modified_date="2026-01-01T00:00:00.000Z")
    new = a_task(id=2, ref=2, modified_date="2026-03-01T00:00:00.000Z")
    mid = a_task(id=3, ref=3, modified_date="2026-02-01T00:00:00.000Z")
    opener, _ = answering([([old, new, mid], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert [row["ref"] for row in board.board_tasks()] == [2, 3, 1]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_only_thirty_items_have_their_own_page_read_and_the_rest_say_less():
    tasks = [a_task(id=100 + n, ref=n + 1, modified_date=f"2026-02-01T00:00:{n:02d}.000Z")
             for n in range(31)]
    opener, _ = answering([(tasks, {})], detail={"description": "<p>Words.</p>"})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert len(rows) == 31
    assert len(opener.details) == 30 == board.MAX_DETAILS
    assert rows[0]["ref"] == 31 and rows[0]["description"] == "Words."
    assert rows[30]["description"] == ""
    assert rows[30]["title"] == "confirm with Jihad"


# --- the user stories -----------------------------------------------------------

def a_story(**over):
    """A user story, as the board sends it: the same fields a task has where the
    board has them, and the noise around them."""
    story = {
        "id": 21,
        "ref": 1,
        "project": 6,
        "subject": "Create cal event",
        "status": 3,
        "status_extra_info": {"name": "In progress", "color": "#E44057", "is_closed": False},
        "assigned_to": None,
        "assigned_to_extra_info": None,
        "owner": 11,
        "owner_extra_info": {"username": "golda", "full_name_display": "Golda", "id": 11},
        "tags": [["volunteer", "#70728F"]],
        "project_extra_info": {"name": "Sudan", "slug": "sudan", "id": 6},
        "created_date": "2026-05-17T14:49:30.354Z",
        "modified_date": "2026-05-18T20:50:08.929Z",
        "finish_date": None,
        "is_closed": False,
        "tasks": [],
        "points": {"1": 2},
        "total_comments": 0,
        "version": 2,
    }
    story.update(over)
    return story


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8", **SETTINGS)
def test_the_stories_of_each_project_are_read_on_their_own_with_the_tag():
    import urllib.parse
    opener, _ = answering([([], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        board.board_tasks()
    queries = [urllib.parse.parse_qs(urllib.parse.urlparse(url).query) for url in opener.story_calls]
    assert [(q["project"][0], q["tags"][0]) for q in queries] == [("6", "volunteer"), ("8", "volunteer")]
    assert all(url.startswith(f"{BOARD_URL}/api/v1/userstories?") for url in opener.story_calls)
    assert not any("project__in" in url for url in opener.story_calls)


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_story_carries_what_the_card_shows():
    story = a_story(assigned_to=11, assigned_to_extra_info={
        "username": "aya", "full_name_display": "Aya Ahmad", "id": 11}, finish_date=None)
    opener, _ = answering([([], {})], stories=[([story], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        (row,) = board.board_tasks()
    assert row["kind"] == "story"
    assert row["ref"] == 1
    assert row["title"] == "Create cal event"
    assert row["status"] == "In progress"
    assert row["is_closed"] is False
    assert row["assignee"] == {"name": "Aya Ahmad", "initials": "AA"}
    assert row["tags"] == ["volunteer"]
    assert row["project_slug"] == "sudan"
    assert row["project_name"] == "Sudan"
    assert row["story_ref"] is None and row["story_subject"] == ""
    assert row["modified_date"] == "2026-05-18T20:50:08.929Z"
    assert row["finished_date"] == ""


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_story_keeps_only_the_fields_a_task_row_has():
    opener, _ = answering([([], {})], stories=[([a_story()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        (story,) = board.board_tasks()
    opener, _ = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        cache.clear()
        (task,) = board.board_tasks()
    assert set(story) == set(task)
    assert "points" not in story and "tasks" not in story and "owner" not in story
    assert "id" not in story and "_id" not in story and "_story" not in story


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_story_s_day_of_finishing_is_the_boards_finish_date():
    """The board names it `finish_date` on a story, `finished_date` on a task."""
    story = a_story(finish_date="2026-06-01T10:00:00.000Z")
    opener, _ = answering([([], {})], stories=[([story], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        (row,) = board.board_tasks()
    assert row["finished_date"] == "2026-06-01T10:00:00.000Z"


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_story_of_another_project_untagged_or_closed_is_left_out():
    rows = [
        a_story(id=1, ref=1),
        a_story(id=2, ref=2, project=9,
                project_extra_info={"name": "Gaza", "slug": "gaza", "id": 9}),
        a_story(id=3, ref=3, tags=[["writing", None]]),
        a_story(id=4, ref=4, tags=[]),
        a_story(id=5, ref=5, status_extra_info={"name": "Done", "is_closed": True}),
        a_story(id=6, ref=6, is_closed=True),
    ]
    opener, _ = answering([([], {})], stories=[(rows, {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        found = board.board_tasks()
    assert [(row["project_slug"], row["ref"]) for row in found] == [("sudan", 1)]
    assert len(opener.story_details) == 1


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_story_with_a_task_to_do_is_replaced_by_its_tasks():
    """The smallest unit a volunteer can do is shown: the task, with the
    story's title on it for context."""
    opener, _ = answering([([a_task(user_story=21)], {})], stories=[([a_story(id=21)], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        found = board.board_tasks()
    assert [(row["kind"], row["ref"]) for row in found] == [("task", 4)]
    assert found[0]["story_ref"] == 1
    assert found[0]["story_subject"] == "Create cal event"


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_story_with_no_task_is_shown_itself():
    opener, _ = answering([([], {})], stories=[([a_story()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        found = board.board_tasks()
    assert [(row["kind"], row["ref"]) for row in found] == [("story", 1)]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_story_whose_tasks_are_not_tagged_is_shown_itself():
    untagged = a_task(user_story=21, tags=[["writing", None]])
    opener, _ = answering([([untagged], {})], stories=[([a_story(id=21)], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        found = board.board_tasks()
    assert [(row["kind"], row["ref"]) for row in found] == [("story", 1)]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_story_whose_tasks_are_closed_is_shown_itself():
    closed = a_task(user_story=21, is_closed=True)
    opener, _ = answering([([closed], {})], stories=[([a_story(id=21)], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        found = board.board_tasks()
    assert [(row["kind"], row["ref"]) for row in found] == [("story", 1)]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8", **SETTINGS)
def test_a_task_of_one_project_does_not_replace_a_story_of_another():
    """The story's own number is only the number in its project: a task of
    another project with the same story number replaces nothing."""
    other = a_task(id=30, ref=7, project=8, user_story=21,
                   project_extra_info={"name": "Cases", "slug": "cases", "id": 8})

    def _open(req, timeout=None):
        url = req.full_url
        if "/userstories/" in url or "/tasks/" in url:
            return FakeResponse(b'{"description": ""}', {})
        if "/userstories" in url:
            body = [a_story(id=21)] if "project=6" in url else []
        else:
            body = [other] if "project=8" in url else []
        return FakeResponse(json.dumps(body).encode(), {})

    with mock.patch.object(board.urllib.request, "urlopen", _open):
        found = board.board_tasks()
    assert sorted((row["project_slug"], row["kind"]) for row in found) == [
        ("cases", "task"), ("sudan", "story")]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_task_and_a_story_with_the_same_number_are_two_rows():
    opener, _ = answering([([a_task(ref=1, user_story=None)], {})],
                          stories=[([a_story(id=21, ref=1)], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        found = board.board_tasks()
    assert sorted((row["kind"], row["ref"]) for row in found) == [("story", 1), ("task", 1)]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_story_the_board_names_twice_is_shown_once():
    opener, _ = answering([([], {})], stories=[([a_story(), a_story()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert len(board.board_tasks()) == 1


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_story_is_described_from_the_story_itself():
    opener, _ = answering([([], {})], stories=[([a_story(id=21)], {})],
                          story_detail={"description": "<p>Write it down.</p>"})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        (row,) = board.board_tasks()
    assert row["description"] == "Write it down."
    assert opener.story_details[0].endswith("/api/v1/userstories/21")
    assert opener.details == []


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_a_story_that_cannot_be_read_is_still_shown():
    def _open(req, timeout=None):
        url = req.full_url
        if "/userstories/" in url:
            raise OSError("no route to host")
        body = [a_story()] if "/userstories?" in url else []
        return FakeResponse(json.dumps(body).encode(), {})

    with mock.patch.object(board.urllib.request, "urlopen", _open):
        (row,) = board.board_tasks()
    assert row["description"] == "" and row["title"] == "Create cal event"


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_the_thirty_pages_are_counted_across_tasks_and_stories():
    tasks = [a_task(id=100 + n, ref=n + 10, user_story=None,
                    modified_date=f"2026-02-01T00:00:{n:02d}.000Z") for n in range(20)]
    stories = [a_story(id=200 + n, ref=n + 1, modified_date=f"2026-02-02T00:00:{n:02d}.000Z")
               for n in range(11)]
    opener, _ = answering([(tasks, {})], stories=[(stories, {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert len(rows) == 31
    assert len(opener.details) + len(opener.story_details) == 30


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8", **SETTINGS)
def test_a_project_whose_stories_fail_is_left_out_whole(caplog):
    """A project is read whole or not at all, so the card never says half of
    what a project holds."""
    def _open(req, timeout=None):
        url = req.full_url
        if "project=8" in url and "/userstories?" in url:
            raise OSError("timed out")
        if "/tasks/" in url or "/userstories/" in url:
            return FakeResponse(b'{"description": ""}', {})
        if "/userstories?" in url:
            return FakeResponse(b"[]", {})
        body = [a_task(id=30, ref=7, project=8,
                       project_extra_info={"name": "Cases", "slug": "cases", "id": 8})] \
            if "project=8" in url else [a_task()]
        return FakeResponse(json.dumps(body).encode(), {})

    with mock.patch.object(board.urllib.request, "urlopen", _open):
        with caplog.at_level("WARNING", logger="dashboard.board"):
            rows = board.board_tasks()
    assert [row["project_slug"] for row in rows] == ["sudan"]
    assert "board read failed for project 8" in caplog.text


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_no_story_read_sends_credentials():
    seen = []

    def _open(req, timeout=None):
        seen.append({k.lower() for k in req.headers})
        url = req.full_url
        if "/userstories/" in url:
            return FakeResponse(b'{"description": ""}', {})
        body = [a_story()] if "/userstories?" in url else []
        return FakeResponse(json.dumps(body).encode(), {})

    with mock.patch.object(board.urllib.request, "urlopen", _open):
        board.board_tasks()
    assert seen and all(h <= {"accept"} for h in seen)


# --- the time one read may take, and a board that has just failed ----------------

class Clock:
    """A clock the test moves by hand. It stands in for both clocks the read
    uses: the monotonic one that measures the budget, and the wall one the cache
    expires by."""

    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock():
    clock = Clock()
    with mock.patch("time.monotonic", clock), mock.patch("time.time", clock):
        yield clock


def a_board_that_takes(clock, cost, by_project=None, fail=lambda url: False, details=None):
    """A board whose every request takes `cost` seconds of the fake clock.

    `by_project` maps a project number to its tasks. It records, for each
    request, the url, the timeout it was given and the seconds that were left of
    the read's budget when it was made."""
    seen = []
    start = clock.now

    def _open(req, timeout=None):
        url = req.full_url
        seen.append({"url": url, "timeout": timeout, "left": READ_BUDGET - (clock.now - start)})
        clock.advance(cost)
        if fail(url):
            raise OSError("timed out")
        if "by_slug" in url:
            return FakeResponse(json.dumps({"id": 6}).encode(), {})
        if "/userstories?" in url:
            return FakeResponse(b"[]", {})
        if "/api/v1/tasks/" in url:
            return FakeResponse(json.dumps({"description": details or ""}).encode(), {})
        project = url.split("project=")[1].split("&")[0]
        return FakeResponse(json.dumps((by_project or {}).get(int(project), [])).encode(), {})

    _open.seen = seen
    return _open


READ_BUDGET = board.READ_BUDGET


def a_project_task(project, slug, ref=1, **over):
    return a_task(id=project * 100 + ref, ref=ref, project=project,
                  project_extra_info={"name": slug.title(), "slug": slug, "id": project}, **over)


def test_the_budget_is_eight_seconds_and_a_failing_board_is_kept_fifteen():
    assert board.READ_BUDGET == 8
    assert board.INCOMPLETE_SECONDS == 15
    assert board.TIMEOUT == 5


def test_a_request_is_never_given_more_than_the_timeout_or_the_time_left(clock):
    budget = board.Budget(8)
    assert budget.timeout() == 5          # plenty left: the usual timeout
    clock.advance(6)
    assert budget.timeout() == pytest.approx(2)  # two seconds left: no more than that
    clock.advance(2)
    with pytest.raises(TimeoutError):     # nothing left: no request at all
        budget.timeout()
    assert budget.spent is True
    assert issubclass(TimeoutError, OSError)


def test_a_read_without_a_budget_uses_the_usual_timeout():
    assert board._timeout(None) == board.TIMEOUT


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8,10", **SETTINGS)
def test_a_read_that_runs_out_of_time_keeps_what_it_has_and_reads_no_more(clock, caplog):
    """Each request takes three seconds. The first project is read in six; the
    second starts with two left, and its stories find nothing left."""
    opener = a_board_that_takes(clock, 3, {
        6: [a_project_task(6, "sudan")], 8: [a_project_task(8, "cases")],
        10: [a_project_task(10, "speakers")]})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        with caplog.at_level("WARNING", logger="dashboard.board"):
            rows = board.board_tasks()
    assert [row["project_slug"] for row in rows] == ["sudan"]
    assert [row["description"] for row in rows] == [""]            # no time to read it
    urls = [call["url"] for call in opener.seen]
    assert sum("project=6" in url for url in urls) == 2           # tasks and stories
    assert sum("project=8" in url for url in urls) == 1           # tasks only: then no time
    assert not any("project=10" in url for url in urls)           # never reached
    assert not any("/api/v1/tasks/" in url for url in urls)       # no description read
    assert caplog.text.count("board read ran out of time") == 1


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8,10", **SETTINGS)
def test_no_request_is_given_more_than_the_timeout_or_the_seconds_left(clock):
    opener = a_board_that_takes(clock, 3, {6: [a_project_task(6, "sudan")]})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        board.board_tasks()
    assert opener.seen
    for call in opener.seen:
        assert call["timeout"] <= board.TIMEOUT
        assert call["timeout"] <= call["left"] + 1e-9
        assert call["left"] > 0


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8,10", **SETTINGS)
def test_a_cut_short_read_is_incomplete_and_is_kept_briefly(clock):
    opener = a_board_that_takes(clock, 3, {6: [a_project_task(6, "sudan")]})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        first = board.board_tasks()
        asked = len(opener.seen)
        clock.advance(10)
        assert board.board_tasks() == first
        assert len(opener.seen) == asked        # kept: nothing asked
        clock.advance(6)                        # sixteen seconds in all
        board.board_tasks()
        assert len(opener.seen) > asked         # asked again


@override_settings(VOLKIT_TASK_BOARD_PROJECT="a,b,c", **SETTINGS)
def test_the_slug_lookups_count_against_the_budget(clock):
    opener = a_board_that_takes(clock, 4)
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        board.board_tasks()
    lookups = [call for call in opener.seen if "by_slug" in call["url"]]
    assert len(lookups) == 2                    # the third found nothing left
    assert all("project=" not in call["url"] for call in opener.seen[len(lookups):])


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_the_descriptions_count_against_the_budget_and_no_row_is_dropped(clock):
    tasks = [a_task(id=100 + n, ref=n + 1, modified_date=f"2026-02-01T00:00:{n:02d}.000Z")
             for n in range(5)]
    opener = a_board_that_takes(clock, 0, {6: tasks}, details="<p>Words.</p>")

    def slow_details(req, timeout=None):
        if "/api/v1/tasks/" in req.full_url:
            clock.advance(3)
        return opener(req, timeout)

    with mock.patch.object(board.urllib.request, "urlopen", slow_details):
        rows = board.board_tasks()
    assert len(rows) == 5                                   # none dropped
    assert [row["description"] for row in rows] == ["Words.", "Words.", "Words.", "", ""]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8,10", **SETTINGS)
def test_a_dead_board_costs_a_bounded_number_of_requests_and_is_then_left_alone(clock):
    """Every request times out. The first call asks once for each project; the
    next ones, for fifteen seconds, ask nobody."""
    opener = a_board_that_takes(clock, 5, fail=lambda url: True)
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert board.board_tasks() == []
        asked = len(opener.seen)
        assert 0 < asked <= 3
        for _ in range(3):                      # the nav bar, the page, the card
            clock.advance(1)
            assert board.board_tasks() == []
        assert len(opener.seen) == asked        # ZERO more requests
        clock.advance(15)
        assert board.board_tasks() == []
        assert len(opener.seen) > asked         # fifteen seconds on: asked again


@override_settings(VOLKIT_TASK_BOARD_PROJECT="sudan,nowhere", **SETTINGS)
def test_a_slug_that_cannot_be_resolved_is_remembered_by_what_was_written(clock):
    """The incomplete answer is kept under the entries as configured, not under
    resolved numbers, so a slug the board would not resolve is not asked again."""
    opener = a_board_that_takes(clock, 0, fail=lambda url: "slug=sudan" in url or "slug=nowhere" in url)
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert board.board_tasks() == []
        asked = len(opener.seen)
        assert asked == 2
        assert board.board_tasks() == []
        assert len(opener.seen) == asked
    assert cache.get(f"volkit:board:partial:{BOARD_URL}:nowhere,sudan:volunteer") == []


@override_settings(VOLKIT_TASK_BOARD_PROJECT="8,6", **SETTINGS)
def test_the_partial_key_does_not_depend_on_the_order_written(clock):
    opener = a_board_that_takes(clock, 0, fail=lambda url: True)
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        board.board_tasks()
        asked = len(opener.seen)
        with override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8"):
            board.board_tasks()
    assert len(opener.seen) == asked


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8", **SETTINGS)
def test_a_complete_read_replaces_the_incomplete_one_and_is_kept_a_minute(clock):
    state = {"down": True}
    both = {6: [a_project_task(6, "sudan")], 8: [a_project_task(8, "cases")]}
    inner = a_board_that_takes(clock, 0, both, fail=lambda url: state["down"] and "project=8" in url)
    with mock.patch.object(board.urllib.request, "urlopen", inner):
        first = board.board_tasks()
        assert [r["project_slug"] for r in first] == ["sudan"]       # one project missing
        state["down"] = False
        asked = len(inner.seen)
        assert board.board_tasks() == first                           # kept: not asked
        assert len(inner.seen) == asked
        clock.advance(16)
        second = board.board_tasks()                                  # the board is up
        assert sorted(r["project_slug"] for r in second) == ["cases", "sudan"]
        asked = len(inner.seen)
        clock.advance(50)                                             # 50 s: still kept
        assert board.board_tasks() == second
        assert len(inner.seen) == asked
        assert cache.get(f"volkit:board:partial:{BOARD_URL}:6,8:volunteer") is None
        clock.advance(11)                                             # past the minute
        board.board_tasks()
        assert len(inner.seen) > asked


# --- the tag is optional ------------------------------------------------------------

NO_TAG = dict(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_TAG="")


def test_the_tag_is_empty_unless_it_is_set():
    from pathlib import Path
    text = (Path(board.__file__).parent.parent / "config" / "settings.py").read_text()
    assert 'VOLKIT_TASK_BOARD_TAG = env("VOLKIT_TASK_BOARD_TAG", default="")' in text


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8", **NO_TAG)
def test_without_a_tag_no_request_carries_one_and_untagged_rows_are_kept():
    untagged = a_task(tags=[])
    opener, calls = answering([([untagged], {})], stories=[([a_story(tags=[])], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert not any("tags=" in url for url in calls + opener.story_calls)
    assert len(calls) == 2 and len(opener.story_calls) == 2     # each project, each list
    assert {row["kind"] for row in rows} == {"task", "story"}    # the task's story is another one
    assert all(row["tags"] == [] for row in rows)


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **NO_TAG)
def test_without_a_tag_a_row_of_another_project_is_still_left_out():
    """The gaza leak case: the board answers with a project that was not asked
    for, and with no tag to check, the project check is what keeps it out."""
    stray = a_task(id=9, ref=9, project=9, tags=[],
                   project_extra_info={"name": "Gaza", "slug": "gaza", "id": 9})
    stray_story = a_story(id=40, ref=9, project=9, tags=[],
                          project_extra_info={"name": "Gaza", "slug": "gaza", "id": 9})
    opener, _ = answering([([a_task(tags=[]), stray], {})], stories=[([stray_story], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert [row["project_slug"] for row in rows] == ["sudan"]
    assert len(opener.story_details) == 0


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **NO_TAG)
def test_without_a_tag_a_closed_row_is_still_left_out():
    done = a_task(is_closed=True, tags=[])
    closed_story = a_story(id=41, ref=7, tags=[], status_extra_info={"name": "Done", "is_closed": True})
    opener, _ = answering([([done], {})], stories=[([closed_story], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert board.board_tasks() == []


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **NO_TAG)
def test_without_a_tag_a_story_with_open_tasks_is_replaced_by_them():
    opener, _ = answering([([a_task(user_story=21, tags=[])], {})],
                          stories=[([a_story(id=21, tags=[])], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert [(row["kind"], row["ref"]) for row in rows] == [("task", 4)]
    assert rows[0]["story_ref"] == 1 and rows[0]["story_subject"] == "Create cal event"


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **NO_TAG)
def test_without_a_tag_a_story_with_no_task_is_shown_itself():
    opener, _ = answering([([], {})], stories=[([a_story(tags=[])], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert [(row["kind"], row["ref"]) for row in rows] == [("story", 1)]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **NO_TAG)
def test_without_a_tag_a_story_whose_only_task_is_closed_is_shown_itself():
    opener, _ = answering([([a_task(user_story=21, tags=[], is_closed=True)], {})],
                          stories=[([a_story(id=21, tags=[])], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert [(row["kind"], row["ref"]) for row in rows] == [("story", 1)]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", VOLKIT_TASK_BOARD_URL=BOARD_URL,
                   VOLKIT_TASK_BOARD_TAG="volunteer")
def test_with_a_tag_it_is_sent_and_an_untagged_row_is_dropped_even_if_the_board_sent_it():
    opener, calls = answering([([a_task(tags=[]), a_task(id=9, ref=9)], {})],
                              stories=[([a_story(tags=[["writing", None]])], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert all("tags=volunteer" in url for url in calls + opener.story_calls)
    assert [row["ref"] for row in rows] == [9]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", VOLKIT_TASK_BOARD_URL=BOARD_URL,
                   VOLKIT_TASK_BOARD_TAG=" VOLUNTEER ")
def test_with_a_tag_the_comparison_ignores_case_and_spaces():
    opener, _ = answering([([a_task(tags=[["Volunteer", None]])], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert len(board.board_tasks()) == 1


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", VOLKIT_TASK_BOARD_URL=BOARD_URL)
def test_the_cache_keeps_a_read_with_a_tag_apart_from_one_without():
    opener, calls = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        with override_settings(VOLKIT_TASK_BOARD_TAG=""):
            board.board_tasks()
            board.board_tasks()
            assert len(calls) == 1               # kept, with no tag
        with override_settings(VOLKIT_TASK_BOARD_TAG="volunteer"):
            board.board_tasks()
            assert len(calls) == 2               # another tag, another answer


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6,8", **NO_TAG)
def test_a_dead_board_with_no_tag_is_remembered_under_the_projects_alone(clock):
    opener = a_board_that_takes(clock, 0, fail=lambda url: True)
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert board.board_tasks() == []
        asked = len(opener.seen)
        assert board.board_tasks() == []
        assert len(opener.seen) == asked
    assert cache.get(f"volkit:board:partial:{BOARD_URL}:6,8:") == []


def release(hang, before):
    """Let a stuck read end and wait for its thread: it logs and writes the
    cache when it does, and that must not land in the next test."""
    import threading
    hang.set()
    for thread in threading.enumerate():
        if thread not in before:
            thread.join(5)


# --- a board whose name will not resolve -------------------------------------

@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_lookup_that_hangs_does_not_hold_the_request_past_the_budget():
    """The timeout of a request does not cover the lookup of the board's name,
    so a name that will not resolve held a worker past gunicorn's 30 seconds and
    the page answered 502. The read now gives up when its budget is spent."""
    import threading
    import time
    before = set(threading.enumerate())
    hang = threading.Event()

    def stuck(req, timeout=None):
        hang.wait(30)
        raise OSError("name resolution")

    started = time.monotonic()
    with mock.patch.object(board, "READ_BUDGET", 0.3), \
            mock.patch.object(board.urllib.request, "urlopen", stuck):
        rows = board.board_tasks()
    release(hang, before)
    assert rows == []
    assert time.monotonic() - started < 5


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_board_that_hung_is_not_asked_again_at_once():
    import threading
    import time
    before = set(threading.enumerate())
    hang = threading.Event()
    asked = []

    def stuck(req, timeout=None):
        asked.append(req.full_url)
        hang.wait(30)
        raise OSError("name resolution")

    with mock.patch.object(board, "READ_BUDGET", 0.3), \
            mock.patch.object(board.urllib.request, "urlopen", stuck):
        board.board_tasks()
        first = len(asked)
        started = time.monotonic()
        rows = board.board_tasks()
    release(hang, before)
    assert rows == []
    assert len(asked) == first
    assert time.monotonic() - started < 0.2


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_mistake_in_our_own_code_is_still_raised():
    def broken(req, timeout=None):
        raise RuntimeError("our own mistake")

    with mock.patch.object(board.urllib.request, "urlopen", broken):
        with pytest.raises(RuntimeError):
            board.board_tasks()


# --- the words are read once for each change ----------------------------------------

def expire_the_list():
    """What a minute does: the rows are asked for again."""
    cache.delete(board._complete_key([6], board._tag()))


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_an_item_s_words_are_read_again_only_after_it_changed():
    tasks = [a_task(id=100 + n, ref=n + 1, modified_date=f"2026-02-01T00:00:{n:02d}.000Z") for n in range(3)]
    opener, calls = answering([(tasks, {})], detail={"description": "<p>Words.</p>"})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        first = board.board_tasks()
        expire_the_list()
        assert board.board_tasks() == first
        assert (len(calls), len(opener.details)) == (2, 3)

        tasks[1]["modified_date"] = "2026-02-02T00:00:00.000Z"
        expire_the_list()
        board.board_tasks()
        assert opener.details[3:] == [opener.details[0].rsplit("/", 1)[0] + "/101"]


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_words_that_could_not_be_read_are_asked_for_again():
    opener, _ = answering([([a_task()], {})], detail={"description": "<p>Words.</p>"})
    failing = []

    def once(req, timeout=None):
        if req.full_url.endswith("/tasks/8") and not failing:
            failing.append(req)
            raise OSError("down")
        return opener(req, timeout)

    with mock.patch.object(board.urllib.request, "urlopen", once):
        assert board.board_tasks()[0]["description"] == ""
        expire_the_list()
        assert board.board_tasks()[0]["description"] == "Words."


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **SETTINGS)
def test_an_item_the_board_stops_listing_is_gone_with_its_words():
    pages = [([a_task()], {}), ([], {})]
    opener, _ = answering(pages, detail={"description": "<p>Words.</p>"})
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        assert board.board_tasks()
        expire_the_list()
        assert board.board_tasks() == []
