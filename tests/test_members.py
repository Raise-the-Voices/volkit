"""Putting a person on the team: the endpoint, and the rules of its form.

The task board holds the membership. This app asks it to write one and shows
the roster it answers with; it keeps no copy of its own, and this test holds
it to that.
"""

import json
from unittest import mock

import pytest
from django.contrib.auth import get_user_model

from dashboard import members, team

URL = "/api/members/"


@pytest.fixture
def editor(db):
    """An editor of this app: a staff member."""
    from conftest import finished_list
    user = get_user_model().objects.create_user(username="c@example.org",
                                                email="c@example.org",
                                                is_staff=True)
    return finished_list(user)


@pytest.fixture
def board(settings):
    """The task board is set, and this app holds the secret for it."""
    settings.VOLKIT_TASK_BOARD_URL = "http://board.example"
    settings.VOLKIT_TASK_BOARD_PROJECT = "sudan"
    settings.VOLKIT_TASK_BOARD_TOKEN = "the-secret"


A_TEAM = {
    "name": "Sudan",
    "slug": "sudan",
    "members": [
        {"name": "Golda", "role_name": "Product Owner", "initials": "G",
         "is_owner": True, "is_you": True},
        {"name": "Muthoni", "role_name": "UX", "initials": "M",
         "is_owner": False, "is_you": False},
    ],
}


class FakeBoard:
    """The board's answer to the write, and what it was asked."""

    def __init__(self, answer=None, error=None):
        self.answer = answer if answer is not None else {
            "team": A_TEAM,
            "added": {"name": "Muthoni", "email": "m@example.org",
                      "role_name": "UX", "is_admin": False},
        }
        self.error = error
        self.sent = []

    def __call__(self, payload):
        self.sent.append(payload)
        if self.error:
            raise self.error
        return self.answer


# --- who may add ------------------------------------------------------------


def test_a_signed_out_person_may_not_add(client, db):
    assert client.post(URL, {"email": "m@example.org"}).status_code in (401, 403)


def test_a_volunteer_may_not_add(client, person, board):
    client.force_login(person)
    assert client.post(URL, {"email": "m@example.org"}).status_code == 403


def test_an_editor_may_add(client, editor, board):
    client.force_login(editor)
    with mock.patch.object(members, "_post", FakeBoard()):
        answer = client.post(URL, {"email": "m@example.org"})
    assert answer.status_code == 201


# --- what is written --------------------------------------------------------


def test_the_address_is_what_is_written(client, editor, board):
    """The address is trimmed and lowercased: one address, one spelling."""
    board = FakeBoard()
    client.force_login(editor)
    with mock.patch.object(members, "_post", board):
        client.post(URL, {"email": "  M@Example.org  "})
    assert board.sent[0]["email"] == "m@example.org"


def test_the_name_and_the_role_are_written_when_there_are(client, editor, board):
    board = FakeBoard()
    client.force_login(editor)
    with mock.patch.object(members, "_post", board):
        client.post(URL, {"email": "m@example.org", "name": " Muthoni ",
                          "role": " UX "})
    assert board.sent[0]["name"] == "Muthoni"
    assert board.sent[0]["role"] == "UX"


def test_the_name_and_the_role_are_left_out_when_there_are_none(client, editor, board):
    """An empty field is not sent: the board's own default is its own."""
    board = FakeBoard()
    client.force_login(editor)
    with mock.patch.object(members, "_post", board):
        client.post(URL, {"email": "m@example.org", "name": "", "role": ""})
    assert "name" not in board.sent[0]
    assert "role" not in board.sent[0]


def test_the_secret_is_sent_with_the_write(client, editor, settings):
    settings.VOLKIT_TASK_BOARD_URL = "http://board.example"
    settings.VOLKIT_TASK_BOARD_TOKEN = "the-secret"
    sent = {}

    def fake_post(payload):
        sent.update(payload)
        return {"team": A_TEAM, "added": {}}

    class FakeRequest:
        def __init__(self, url, body, method, headers):
            sent["headers"] = headers
            sent["url"] = url

    client.force_login(editor)
    with mock.patch.object(members.urllib.request, "Request", FakeRequest), \
            mock.patch.object(members.urllib.request, "urlopen") as opened:
        opened.return_value.__enter__.return_value = mock.MagicMock()
        opened.return_value.__enter__.return_value.read.return_value = b'{"team": {}}'
        client.post(URL, {"email": "m@example.org"})
    assert sent["headers"]["X-Volkit-Token"] == "the-secret"
    assert sent["url"] == "http://board.example/api/v1/team/members"


# --- what is refused --------------------------------------------------------


def test_the_address_is_needed(client, editor, board):
    client.force_login(editor)
    answer = client.post(URL, {"name": "Muthoni"})
    assert answer.status_code == 400
    assert "email" in str(answer.data).lower()


def test_something_that_is_not_an_address_is_refused(client, editor, board):
    client.force_login(editor)
    assert client.post(URL, {"email": "not-an-address"}).status_code == 400


def test_an_address_that_is_too_long_is_refused(client, editor, board):
    client.force_login(editor)
    long = "a" * (members.MEMBER_EMAIL_MAX + 1) + "@example.org"
    assert client.post(URL, {"email": long}).status_code == 400


def test_a_name_that_is_too_long_is_refused(client, editor, board):
    client.force_login(editor)
    long = "n" * (members.MEMBER_NAME_MAX + 1)
    assert client.post(URL, {"email": "m@example.org", "name": long}).status_code == 400


def test_a_role_that_is_too_long_is_refused(client, editor, board):
    client.force_login(editor)
    long = "r" * (members.MEMBER_ROLE_MAX + 1)
    assert client.post(URL, {"email": "m@example.org", "role": long}).status_code == 400


def test_with_no_secret_nobody_may_be_added(client, editor, settings):
    """The secret unset: the write is closed, and it says so."""
    settings.VOLKIT_TASK_BOARD_URL = "http://board.example"
    settings.VOLKIT_TASK_BOARD_TOKEN = ""
    client.force_login(editor)
    answer = client.post(URL, {"email": "m@example.org"})
    assert answer.status_code == 503


def test_with_no_board_nobody_may_be_added(client, editor, settings):
    settings.VOLKIT_TASK_BOARD_URL = ""
    settings.VOLKIT_TASK_BOARD_TOKEN = "the-secret"
    client.force_login(editor)
    assert client.post(URL, {"email": "m@example.org"}).status_code == 503


# --- when the board is down -------------------------------------------------


def test_a_board_that_is_down_says_nobody_was_added(client, editor, board):
    client.force_login(editor)
    with mock.patch.object(members, "_post", FakeBoard(error=OSError("connection refused"))):
        answer = client.post(URL, {"email": "m@example.org"})
    assert answer.status_code == 503
    assert "connection refused" in str(answer.data)


def test_the_boards_own_message_is_passed_on(client, editor, board):
    """The board says which role was not found: that is the useful message."""
    import urllib.error

    def refuse(payload):
        raise urllib.error.HTTPError(
            "http://board.example/api/v1/team/members", 400, "Bad Request",
            {}, __import__("io").BytesIO(
                json.dumps({"error": "There is no role called Nonsense."}).encode()))

    client.force_login(editor)
    with mock.patch.object(members, "_post", refuse):
        answer = client.post(URL, {"email": "m@example.org", "role": "Nonsense"})
    assert answer.status_code == 400
    assert "There is no role called Nonsense." in str(answer.data)


def test_a_board_that_refuses_keeps_its_own_status(client, editor, board):
    """A refusal is the board's answer, not a broken service: the card tells
    the two apart, and shows the board's own message."""
    import urllib.error

    def refuse(payload):
        raise urllib.error.HTTPError(
            "http://board.example/api/v1/team/members", 409, "Conflict",
            {}, __import__("io").BytesIO(
                json.dumps(
                    {"error": "That person is already on this team."}).encode()))

    client.force_login(editor)
    with mock.patch.object(members, "_post", refuse):
        answer = client.post(URL, {"email": "m@example.org"})
    assert answer.status_code == 409
    assert "already on this team" in str(answer.data)


def test_a_board_that_is_down_is_not_the_boards_answer(client, editor, board):
    """A board that cannot be reached is not a refusal: the page says the
    board could not be reached, and the status says so too."""
    import urllib.error

    def down(payload):
        raise urllib.error.HTTPError(
            "http://board.example/api/v1/team/members", 502, "Bad Gateway",
            {}, __import__("io").BytesIO(b""))

    client.force_login(editor)
    with mock.patch.object(members, "_post", down):
        answer = client.post(URL, {"email": "m@example.org"})
    assert answer.status_code == 503


def test_a_board_that_answers_something_unreadable_says_so(client, editor, board):
    client.force_login(editor)
    with mock.patch.object(members, "_post", FakeBoard(answer={"team": "not a team"})):
        answer = client.post(URL, {"email": "m@example.org"})
    assert answer.status_code == 503


# --- what comes back --------------------------------------------------------


def test_the_roster_comes_back_with_the_add(client, editor, board):
    client.force_login(editor)
    with mock.patch.object(members, "_post", FakeBoard()):
        answer = client.post(URL, {"email": "m@example.org"})
    assert answer.json()["members"][1]["name"] == "Muthoni"
    assert answer.json()["added"]["role_name"] == "UX"


def test_the_old_roster_is_let_go(client, editor, board):
    """The board changed: the copy this app holds is the old one, and is let
    go so the next read asks the board again."""
    client.force_login(editor)
    with mock.patch.object(team, "_fetch", return_value={"team": A_TEAM}):
        team.team_for("m@example.org")
    key = team._cache_key("m@example.org")
    from django.core.cache import cache
    assert cache.get(key) is not None
    with mock.patch.object(members, "_post", FakeBoard()):
        client.post(URL, {"email": "m@example.org"})
    assert cache.get(key) is None


# --- what this app keeps ---------------------------------------------------


def test_this_app_keeps_no_member_of_its_own():
    """The board holds the membership. This app has no table for it."""
    names = {model.__name__ for model in get_user_model().objects.get_queryset().model._meta.apps.get_models()}
    from dashboard import models
    tables = {model.__name__ for model in models.__dict__.values()
               if isinstance(model, type) and hasattr(model, "_meta")}
    assert not any("member" in name.lower() for name in tables), tables
