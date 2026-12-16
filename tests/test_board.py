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
        "tags": [],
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


def answering(pages, detail=None, slugs=None):
    """The board's answer: a list of (body, headers) per page read.

    The list of a project's tasks and the task itself are two reads, so the
    calls are counted apart: `calls` holds the list reads, and `details` the
    reads of a task's own page. `detail` is what a task's own page answers
    with; it is empty by default, the way a task with no description answers.
    `slugs` maps a slug to the board's answer for it: a project looked up by
    its slug is a third kind of read, counted apart in `lookups`."""
    calls = []
    details = []
    lookups = []

    def _open(req, timeout=None):
        url = req.full_url
        if "/api/v1/projects/by_slug" in url:
            lookups.append(req)
            answer = (slugs or {}).get(url.split("slug=", 1)[1])
            if answer is None:
                raise urllib.error.HTTPError(url, 404, "not found", {}, None)
            return FakeResponse(json.dumps(answer).encode(), {})
        if "/api/v1/tasks/" in url:
            details.append(url)
            return FakeResponse(json.dumps(detail or {"description": ""}).encode(), {})
        calls.append(url)
        body, headers = pages[min(len(calls) - 1, len(pages) - 1)]
        return FakeResponse(json.dumps(body).encode(), headers)

    _open.calls = calls
    _open.details = details
    _open.lookups = lookups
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
        "description", "url",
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
    task = a_task(tags=[["writing", "#ff0000"], ["urgent", None]])
    opener, _ = answering([([task], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert row["tags"] == ["writing", "urgent"]


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_finished_task_says_when_it_was_finished():
    task = a_task(
        status_extra_info={"name": "Done", "color": "#70728F", "is_closed": True},
        is_closed=True,
        finished_date="2026-06-01T10:00:00.000Z",
    )
    opener, _ = answering([([task], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert row["is_closed"] is True
    assert row["finished_date"] == "2026-06-01T10:00:00.000Z"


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


# --- the task's own page ------------------------------------------------------

@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_WEB_URL="",
                   VOLKIT_TASK_BOARD_PROJECT="6")
def test_without_the_pages_address_the_api_s_address_is_used():
    """The board's API and its pages are two addresses. Without the setting
    for the pages, the API's address is the best there is, so a task still has
    a link."""
    opener, _ = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert row["url"] == f"{BOARD_URL}/project/sudan/task/4"


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL,
                   VOLKIT_TASK_BOARD_WEB_URL="https://tasks.example",
                   VOLKIT_TASK_BOARD_PROJECT="6")
def test_the_task_points_at_the_board_s_own_page():
    """The board holds the task, so the row points there: the work is done
    where the task lives."""
    opener, _ = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert row["url"] == "https://tasks.example/project/sudan/task/4"


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL,
                   VOLKIT_TASK_BOARD_WEB_URL="https://tasks.example/",
                   VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_trailing_slash_does_not_double_up():
    opener, _ = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        row = board.board_tasks()[0]
    assert row["url"] == "https://tasks.example/project/sudan/task/4"


def test_a_task_without_a_project_or_a_number_has_no_page():
    """A row with nowhere to point says nothing rather than pointing at the
    board's front door."""
    assert board.task_url({"project_slug": "sudan", "ref": None}) == ""
    assert board.task_url({"project_slug": "", "ref": 4}) == ""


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
    with override_settings(VOLKIT_TASK_BOARD_PROJECT="9"):
        with mock.patch.object(board.urllib.request, "urlopen", opener):
            board.board_tasks()
    assert len(calls) == 2
    assert "project=9" in calls[1]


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


@override_settings(VOLKIT_TASK_BOARD_URL=BOARD_URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_failure_is_not_kept_in_the_cache():
    """A board that was down is read again next time: it may be up by then."""
    with mock.patch.object(board.urllib.request, "urlopen",
                           side_effect=OSError("no route to host")):
        assert board.board_tasks() == []
    opener, calls = answering([([a_task()], {})])
    with mock.patch.object(board.urllib.request, "urlopen", opener):
        rows = board.board_tasks()
    assert len(rows) == 1
    assert len(calls) == 1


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
