"""One fresh read of one board item: what it says about being closed, and every
doubt answered with None. The closed shape has not been seen on the real board, so
both shapes the board could use are held here as fixtures."""

import json
import socket
import urllib.error
from unittest import mock

import pytest
from django.test import override_settings

from dashboard import board

from test_board import FakeResponse

URL = "https://tasks.example"
OPEN_TASK = {"id": 8, "ref": 4, "project": 6, "subject": "Confirm with Jihad", "description": "<p>secret</p>",
             "is_closed": False, "finished_date": None,
             "status_extra_info": {"name": "New", "is_closed": False}, "assigned_to": None}
CLOSED_BY_FLAG = {**OPEN_TASK, "is_closed": True, "finished_date": "2026-12-01T10:00:00Z"}
CLOSED_BY_STATUS = {**OPEN_TASK, "is_closed": False, "status_extra_info": {"name": "Done", "is_closed": True}}

SETTINGS = dict(VOLKIT_TASK_BOARD_URL=URL, VOLKIT_TASK_BOARD_PROJECT="sudan")


def board_says(answer, seen=None, status=200):
    def _open(req, timeout=None):
        url = req.full_url
        if seen is not None:
            seen.append((url, timeout, dict(req.header_items()), req.get_method(), req.data))
        if "by_slug" in url:
            return FakeResponse(json.dumps({"id": 6, "slug": "sudan"}).encode(), {})
        if status != 200:
            raise urllib.error.HTTPError(url, status, "x", {}, None)
        if isinstance(answer, Exception):
            raise answer
        return FakeResponse(answer if isinstance(answer, bytes) else json.dumps(answer).encode(), {})
    return _open


def read(item="board:sudan:task:4", **kw):
    with mock.patch("urllib.request.urlopen", board_says(**kw)):
        return board.board_item(item)


@override_settings(**SETTINGS)
def test_an_open_item_is_not_closed():
    assert read(answer=OPEN_TASK) == {"title": "Confirm with Jihad", "is_closed": False}


@override_settings(**SETTINGS)
@pytest.mark.parametrize("shape", [CLOSED_BY_FLAG, CLOSED_BY_STATUS], ids=["flag", "status"])
def test_a_closed_item_in_either_shape_is_closed(shape):
    assert read(answer=shape)["is_closed"] is True


@override_settings(**SETTINGS)
@pytest.mark.parametrize("flag", ["true", 1, "yes", None, []])
def test_only_a_real_true_closes_it(flag):
    answer = {**OPEN_TASK, "is_closed": flag, "status_extra_info": {"is_closed": flag}}
    assert read(answer=answer)["is_closed"] is False


@override_settings(**SETTINGS)
def test_a_story_is_read_from_the_story_path():
    seen = []
    story = {**CLOSED_BY_FLAG, "ref": 9}
    assert read("board:sudan:story:9", answer=story, seen=seen)["is_closed"] is True
    url = [u for u, *_ in seen if "by_slug" not in u][0]
    assert url.startswith(f"{URL}/api/v1/userstories/by_ref?") and "ref=9" in url and "project=6" in url


@override_settings(**SETTINGS)
def test_the_read_sends_no_credentials_and_writes_nothing():
    seen = []
    read(answer=OPEN_TASK, seen=seen)
    for _, timeout, headers, method, data in seen:
        assert method == "GET" and data is None and timeout <= 5
        assert not {"Authorization", "X-volkit-token", "Cookie"} & set(headers)


@override_settings(**SETTINGS)
def test_the_answer_is_never_cached():
    seen = []
    with mock.patch("urllib.request.urlopen", board_says(OPEN_TASK, seen)):
        board.board_item("board:sudan:task:4")
        board.board_item("board:sudan:task:4")
    assert len([u for u, *_ in seen if "by_ref" in u]) == 2


@override_settings(**SETTINGS)
def test_the_description_is_not_in_the_answer():
    assert "secret" not in json.dumps(read(answer=OPEN_TASK))


@override_settings(**SETTINGS)
def test_no_description_reaches_the_log(caplog):
    with caplog.at_level("DEBUG"):
        read(answer=OPEN_TASK)
        read(answer=b"not json")
    assert "secret" not in caplog.text


@override_settings(**SETTINGS)
@pytest.mark.parametrize("status", [404, 500, 403])
def test_a_board_that_refuses_is_a_doubt(status):
    assert read(answer={}, status=status) is None


@override_settings(**SETTINGS)
@pytest.mark.parametrize("fault", [socket.timeout("slow"), TimeoutError("slow"), urllib.error.URLError("down")])
def test_a_slow_or_dead_board_is_a_doubt(fault):
    assert read(answer=fault) is None


@override_settings(**SETTINGS)
@pytest.mark.parametrize("answer", [b"not json", b"[]", b'"closed"', b"null", b"{}"])
def test_a_malformed_answer_is_a_doubt(answer):
    assert read(answer=answer) is None


@override_settings(**SETTINGS)
@pytest.mark.parametrize("over", [{"ref": 5}, {"project": 7}, {"ref": "4"}, {"project": True}, {"ref": None}])
def test_an_answer_for_another_item_is_not_trusted(over):
    assert read(answer={**CLOSED_BY_FLAG, **over}) is None


@override_settings(**SETTINGS)
@pytest.mark.parametrize("item", [
    "board:sudan:task:0", "board:sudan:task:-1", "board:sudan:bug:4", "local:4", "board:sudan:task:4/../x",
    "board:sudan:task:4\n", "board:SUDAN:task:4", "board::task:4", "board:sudan:task:99999999999",
    "board:sudan:task:4?x=1", "", None, 4])
def test_an_id_that_is_not_a_row_id_is_refused_without_asking(item):
    seen = []
    with mock.patch("urllib.request.urlopen", board_says(OPEN_TASK, seen)):
        assert board.board_item(item) is None
    assert seen == []


@override_settings(**SETTINGS)
def test_a_project_that_is_not_configured_is_refused_without_asking():
    seen = []
    with mock.patch("urllib.request.urlopen", board_says(OPEN_TASK, seen)):
        assert board.board_item("board:other:task:4") is None
    assert seen == []


@override_settings(VOLKIT_TASK_BOARD_URL=URL, VOLKIT_TASK_BOARD_PROJECT="6")
def test_a_configured_id_allows_its_slug_and_no_other():
    assert read(answer=OPEN_TASK)["is_closed"] is False
    def unknown(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 404, "x", {}, None)
    with mock.patch("urllib.request.urlopen", unknown):
        assert board.board_item("board:nowhere:task:4") is None


@override_settings(VOLKIT_TASK_BOARD_URL=URL, VOLKIT_TASK_BOARD_PROJECT="sudan,kenya")
def test_one_of_several_configured_projects_is_allowed():
    assert read("board:kenya:task:4", answer=OPEN_TASK) is not None


@override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_TASK_BOARD_PROJECT="sudan")
def test_the_board_unset_is_off():
    seen = []
    with mock.patch("urllib.request.urlopen", board_says(OPEN_TASK, seen)):
        assert board.board_item("board:sudan:task:4") is None
    assert seen == []


@override_settings(VOLKIT_TASK_BOARD_URL=URL, VOLKIT_TASK_BOARD_PROJECT="")
def test_no_project_is_off():
    assert read(answer=OPEN_TASK) is None


@override_settings(**SETTINGS)
def test_the_whole_read_is_held_to_the_timeout():
    with mock.patch("dashboard.board.time.monotonic", side_effect=[0, 0, 0, 100, 100, 100]):
        with mock.patch("urllib.request.urlopen", board_says(OPEN_TASK)):
            assert board.board_item("board:sudan:task:4") is None
