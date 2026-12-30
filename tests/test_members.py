"""Putting a person on the team: the endpoint, and the rules of its form.

The task board holds the membership. This app asks it to write one and shows
the roster it answers with; it keeps no copy of its own, and this test holds
it to that.
"""

import json
from unittest import mock

import pytest
from django.contrib.auth import get_user_model

from dashboard import members, people, team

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
    settings.VOLKIT_TASK_BOARD_ROLE = "Stakeholder"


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


def test_the_name_is_written_when_there_is_one(client, editor, board):
    board = FakeBoard()
    client.force_login(editor)
    with mock.patch.object(members, "_post", board):
        client.post(URL, {"email": "m@example.org", "name": " Muthoni "})
    assert board.sent[0]["name"] == "Muthoni"


def test_the_name_is_left_out_when_there_is_none(client, editor, board):
    """An empty name is not sent: the board's own default is its own."""
    board = FakeBoard()
    client.force_login(editor)
    with mock.patch.object(members, "_post", board):
        client.post(URL, {"email": "m@example.org", "name": ""})
    assert "name" not in board.sent[0]


# --- the card adds volunteers only -----------------------------------------

WHAT_A_CLIENT_MAY_TRY = [
    {"role": "Product Owner"},
    {"role": "owner"},
    {"role": ""},
    {"admin": True},
    {"is_staff": True},
    {"role": "Product Owner", "admin": True, "is_staff": True, "is_admin": True},
]


@pytest.mark.parametrize("extra", WHAT_A_CLIENT_MAY_TRY)
def test_the_board_always_gets_the_configured_role(client, editor, board, extra):
    """Whatever the client sends, the role on the wire is the volunteer role,
    and nothing else the client sent reaches the board."""
    fake = FakeBoard()
    client.force_login(editor)
    with mock.patch.object(members, "_post", fake):
        answer = client.post(URL, {"email": "m@example.org", "name": "M", **extra},
                             content_type="application/json")
    assert answer.status_code == 201
    assert fake.sent == [{"email": "m@example.org", "name": "M", "role": "Stakeholder"}]


@pytest.mark.parametrize("extra", WHAT_A_CLIENT_MAY_TRY)
def test_the_account_from_the_card_is_never_staff(client, editor, board, extra):
    client.force_login(editor)
    with mock.patch.object(members, "_post", FakeBoard()):
        client.post(URL, {"email": "m@example.org", **extra},
                    content_type="application/json")
    assert get_user_model().objects.get(email="m@example.org").is_staff is False


def test_an_account_that_is_staff_already_is_left_as_it_was(client, editor, board):
    get_user_model().objects.create_user(username="s@example.org",
                                         email="s@example.org", is_staff=True)
    client.force_login(editor)
    with mock.patch.object(members, "_post", FakeBoard()):
        answer = client.post(URL, {"email": "s@example.org"})
    assert answer.status_code == 201
    assert get_user_model().objects.get(email="s@example.org").is_staff is True


def test_the_role_is_not_a_field_of_the_form():
    assert "role" not in members.MemberAddSerializer().fields
    assert not hasattr(members, "MEMBER_ROLE_MAX")


def test_with_no_volunteer_role_nobody_may_be_added(client, editor, board, settings):
    """The role unset: the write is closed like with no board or no secret.
    The board is not called and no account is made."""
    settings.VOLKIT_TASK_BOARD_ROLE = ""
    fake = FakeBoard()
    client.force_login(editor)
    with mock.patch.object(members, "_post", fake):
        answer = client.post(URL, {"email": "m@example.org", "role": "Product Owner"})
    assert answer.status_code == 503
    assert "Nobody may be added" in answer.json()["error"]
    assert fake.sent == []
    assert not get_user_model().objects.filter(email="m@example.org").exists()


def test_the_secret_is_sent_with_the_write(client, editor, settings):
    settings.VOLKIT_TASK_BOARD_URL = "http://board.example"
    settings.VOLKIT_TASK_BOARD_TOKEN = "the-secret"
    settings.VOLKIT_TASK_BOARD_ROLE = "Stakeholder"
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
            mock.patch.object(members, "open_secret") as opened:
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


def test_with_no_secret_nobody_may_be_added(client, editor, settings):
    """The secret unset: the write is closed, and it says so."""
    settings.VOLKIT_TASK_BOARD_URL = "http://board.example"
    settings.VOLKIT_TASK_BOARD_TOKEN = ""
    settings.VOLKIT_TASK_BOARD_ROLE = "Stakeholder"
    client.force_login(editor)
    answer = client.post(URL, {"email": "m@example.org"})
    assert answer.status_code == 503


def test_with_no_board_nobody_may_be_added(client, editor, settings):
    settings.VOLKIT_TASK_BOARD_URL = ""
    settings.VOLKIT_TASK_BOARD_TOKEN = "the-secret"
    settings.VOLKIT_TASK_BOARD_ROLE = "Stakeholder"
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


# --- the account the person signs in with ------------------------------------


def test_the_add_makes_an_account_here(client, editor, board):
    """A person put on the team can start here as well: the card makes the
    account the same way /people/ makes one."""
    client.force_login(editor)
    with mock.patch.object(members, "_post", FakeBoard()):
        answer = client.post(URL, {"email": "m@example.org"})
    assert answer.json()["account"]["ok"] is True
    user = get_user_model().objects.get(email="m@example.org")
    assert not user.has_usable_password()


def test_the_account_is_what_the_sign_in_claims(client, editor, board):
    """Without the account the person would get a second one at their first
    sign-in. With it, the sign-in finds the one that is here."""
    from dashboard.auth import Callback
    client.force_login(editor)
    with mock.patch.object(members, "_post", FakeBoard()):
        client.post(URL, {"email": "m@example.org"})
    user, _ = Callback().get_or_create_user(
        {"sub": "1", "email": "m@example.org", "email_verified": True})
    assert user.email == "m@example.org"
    assert get_user_model().objects.filter(email="m@example.org").count() == 1


def test_the_account_is_not_made_when_the_board_refuses(client, editor, board):
    """The board write comes first: if it did not happen, no half-made person
    is left behind."""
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
    assert not get_user_model().objects.filter(email="m@example.org").exists()


def test_the_account_failing_is_said(client, editor, board):
    """An add that did not finish is not a quiet success: the answer says the
    account could not be made."""
    def down(*a, **k):
        raise OSError("the database is away")
    client.force_login(editor)
    with mock.patch.object(members, "_post", FakeBoard()), \
            mock.patch.object(people, "_account", down):
        answer = client.post(URL, {"email": "m@example.org"})
    assert answer.status_code == 201
    assert answer.json()["account"]["ok"] is False
    assert "the database is away" in answer.json()["account"]["said"]


def test_no_crm_user_is_made_from_the_card(client, editor, board, settings):
    """The CRM is added from the page at /people/, which is the place that
    knows about all three."""
    settings.VOLKIT_CRM_URL = "http://crm.example"
    settings.VOLKIT_CRM_DB = "rtv"
    settings.VOLKIT_CRM_USER = "volkit"
    settings.VOLKIT_CRM_KEY = "k"
    called = []
    with mock.patch.object(members, "_post", FakeBoard()), \
            mock.patch.object(people, "_crm", lambda *a: called.append(a) or "added"):
        client.post(URL, {"email": "m@example.org"})
    assert not called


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


def test_the_editor_still_sees_the_new_teammate_after_a_reload(client, editor, board):
    """The roster is held for each reader, and the editor's own is one of them."""
    client.force_login(editor)
    session = client.session
    session["email_verified"] = True
    session.save()

    def seen(names):
        roster = {**A_TEAM, "members": [{"name": name} for name in names]}
        with mock.patch.object(team, "_fetch", return_value={"team": roster}):
            return [m["name"] for m in client.get("/api/team/").json()["team"]["members"]]

    assert seen(["Golda"]) == ["Golda"]
    with mock.patch.object(members, "_post", FakeBoard()):
        assert client.post(URL, {"email": "m@example.org"}).status_code == 201
    assert seen(["Golda", "Muthoni"]) == ["Golda", "Muthoni"]
