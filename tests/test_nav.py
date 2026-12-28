"""The nav bar's own data: the places, their marks, and what each says.

The bar is a component other apps mount, so what this endpoint says is part
of how it is used. These tests sign a person in and read the row the bar
draws.
"""

from unittest import mock

import pytest
from django.test import override_settings

from dashboard import nav
from dashboard.session import EMAIL_VERIFIED

PLACES_ON = {
    "VOLKIT_TASK_BOARD_URL": "https://tasks.example/",
    "VOLKIT_CASES_URL": "https://cases.example/",
    "VOLKIT_TEAM_CHAT_URL": "https://chat.example/",
    "VOLKIT_HELP_NAME": "amebo",
}


def a_task(name="Aya Almadhon", closed=False):
    """A task of the board, as this app reads it."""
    return {"ref": 1, "title": "t", "status": "New", "is_closed": closed,
            "finished_date": None, "assignee": {"name": name, "initials": "AA"},
            "tags": [], "story_ref": None, "story_subject": "",
            "project_slug": "sudan", "modified_date": "2026-05-17T20:50:08.929Z"}


@pytest.fixture
def person_signed_in(client, person):
    """A person signed in, with a name the board knows them by."""
    person.first_name = "Aya"
    person.last_name = "Almadhon"
    person.save()
    client.force_login(person)
    session = client.session
    session[EMAIL_VERIFIED] = True
    session.save()
    return client


# --- the marks --------------------------------------------------------------

def verify_email(client):
    """What the sign-in writes when the provider verified the address."""
    session = client.session
    session["email_verified"] = True
    session.save()


@override_settings(**PLACES_ON)
def test_each_place_carries_the_mark_of_its_kind(client, person_signed_in):
    """The mark says what the place is and not what it is called, so it comes
    from the place's kind."""
    with mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    assert {t["label"]: t["kind"] for t in got} == {
        "Task board": "board", "Cases": "cases", "Onboarding guide": "guide",
        "Team chat": "chat", "amebo": "person",
    }


@override_settings(**PLACES_ON)
def test_a_place_an_admin_wrote_is_not_a_place_in_the_bar(client, person_signed_in):
    """The bar carries the places a volunteer goes to and nothing else. A place
    an admin has written down that no setting names is in the footer's list."""
    from dashboard.models import NavPlace
    NavPlace.objects.create(label="RTV site", url="https://raisethevoices.org/")
    with mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()
    labels = [t["label"] for t in got["tools"]]
    assert "RTV site" not in labels
    # The footer's own list still holds it.
    assert "RTV site" in [p["label"] for p in got["places"]]


@override_settings(**PLACES_ON)
def test_a_place_an_admin_wrote_keeps_the_mark_of_the_place_it_names(client, person_signed_in):
    """The admin's own words for the task board still carry the board's mark, and
    the bar carries the place once: the admin's words replace the setting's."""
    from dashboard.models import NavPlace
    NavPlace.objects.create(label="Tasks", url="https://tasks.example/")
    with mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    board_pill = [t for t in got if t["label"] == "Tasks"]
    assert len(board_pill) == 1
    assert board_pill[0]["kind"] == "board"
    # The setting's own words for the same place are not shown as well.
    assert [t["label"] for t in got].count("Task board") == 0


# --- the notes --------------------------------------------------------------

@override_settings(**PLACES_ON)
def test_the_task_board_says_how_many_are_open_for_the_person(client, person_signed_in):
    """The count is the board's own: it holds the tasks and knows who holds
    what, so this app reads it and counts what it says."""
    tasks = [a_task(), a_task(), a_task(name="Someone Else"), a_task(closed=True)]
    with mock.patch.object(nav, "board_tasks", return_value=tasks), \
            mock.patch.object(nav, "stale_cases", return_value=[]), \
            mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    notes = {t["label"]: t.get("note", "") for t in got}
    assert notes["Task board"] == "2 open for you"


@override_settings(**PLACES_ON)
def test_the_cases_say_how_many_need_attention(client, person_signed_in):
    with mock.patch.object(nav, "board_tasks", return_value=[]), \
            mock.patch.object(nav, "stale_cases", return_value=[1, 2, 3]), \
            mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    notes = {t["label"]: t.get("note", "") for t in got}
    assert notes["Cases"] == "3 need attention"


@override_settings(**PLACES_ON)
def test_the_team_chat_names_the_channel_and_the_person_names_themselves(client, person_signed_in):
    verify_email(client)
    team = {"name": "Sudan team", "slug": "sudan", "members": [], "next_call": None}
    with mock.patch.object(nav, "board_tasks", return_value=[]), \
            mock.patch.object(nav, "stale_cases", return_value=[]), \
            mock.patch.object(nav, "team_for", return_value=team):
        got = client.get("/api/nav/").json()
    notes = {t["label"]: t.get("note", "") for t in got["tools"]}
    assert notes["Team chat"] == "#sudan"
    assert notes["amebo"] == "@amebo in Slack"


@override_settings(**PLACES_ON)
def test_a_place_with_nothing_waiting_says_nothing(client, person_signed_in):
    """There is no number to put on a place that has none."""
    with mock.patch.object(nav, "board_tasks", return_value=[]), \
            mock.patch.object(nav, "stale_cases", return_value=[]), \
            mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    notes = {t["label"]: t.get("note", "") for t in got}
    assert notes["Task board"] == ""
    assert notes["Cases"] == ""
    assert notes["Team chat"] == ""


@override_settings(**PLACES_ON)
def test_a_board_that_cannot_be_read_gives_no_number_at_all(client, person_signed_in):
    """The board being down is no reason to say a wrong number. The place
    carries no note, and the place still works."""
    with mock.patch.object(nav, "board_tasks", return_value=[]), \
            mock.patch.object(nav, "stale_cases", return_value=[]), \
            mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    board_pill = [t for t in got if t["label"] == "Task board"][0]
    assert "note" not in board_pill
    assert board_pill["url"] == "https://tasks.example/"


# --- the team chip ----------------------------------------------------------

@override_settings(**PLACES_ON)
def test_the_person_is_given_their_team(client, person_signed_in):
    """The chip on the bar names the team the chat's note names, so the two
    cannot disagree."""
    verify_email(client)
    team = {"name": "Sudan team", "slug": "sudan", "members": [], "next_call": None}
    with mock.patch.object(nav, "board_tasks", return_value=[]), \
            mock.patch.object(nav, "stale_cases", return_value=[]), \
            mock.patch.object(nav, "team_for", return_value=team):
        got = client.get("/api/nav/").json()["me"]
    assert got["team"] == "Sudan team"


@override_settings(**PLACES_ON)
def test_a_person_in_no_team_gets_no_chip(client, person_signed_in):
    """A badge that named a team would be made up."""
    with mock.patch.object(nav, "board_tasks", return_value=[]), \
            mock.patch.object(nav, "stale_cases", return_value=[]), \
            mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["me"]
    assert "team" not in got


# --- the row ----------------------------------------------------------------

@override_settings(**PLACES_ON)
def test_the_two_places_that_share_an_address_keep_both_their_rows(client, person_signed_in):
    """The chat and the person are spoken in the same place, and both are
    places a volunteer goes to."""
    with mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    labels = [t["label"] for t in got]
    assert "Team chat" in labels
    assert "amebo" in labels
    chat = [t for t in got if t["label"] == "Team chat"][0]
    person_pill = [t for t in got if t["label"] == "amebo"][0]
    assert chat["url"] == person_pill["url"]
    assert chat["kind"] != person_pill["kind"]


@override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                   VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME="")
def test_a_place_that_is_not_set_is_left_out(client, person_signed_in):
    """Unset means off, never an error. The guide is not a setting: the
    onboarding list names it, so it is always there."""
    with mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    assert [t["label"] for t in got] == ["Onboarding guide"]


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/",
                   VOLKIT_CASES_URL="", VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME="")
def test_the_guide_survives_a_place_that_shares_its_address(client, person_signed_in):
    """A deployment that points the chat at the guide must not make the guide
    vanish: they are two places."""
    with mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    assert [t["label"] for t in got] == ["Task board", "Onboarding guide"]


# --- the board's items: tasks and stories ----------------------------------------

def _the_board_answers(story_assignee, task_assignee, tags=("volunteer",)):
    """A board with one story and one task of it, both tagged and open, as the
    board answers: the person is named on the one and on the other."""
    import json

    def person(name):
        return {"full_name_display": name} if name else None

    story = {"id": 21, "ref": 1, "project": 6, "subject": "s", "tags": [[t, None] for t in tags],
             "status_extra_info": {"name": "New", "is_closed": False},
             "assigned_to_extra_info": person(story_assignee),
             "project_extra_info": {"name": "Sudan", "slug": "sudan", "id": 6},
             "modified_date": "2026-05-18T00:00:00Z"}
    task = {"id": 8, "ref": 4, "project": 6, "subject": "t", "user_story": 21,
            "tags": [[t, None] for t in tags],
            "status_extra_info": {"name": "New", "is_closed": False},
            "assigned_to_extra_info": person(task_assignee),
            "project_extra_info": {"name": "Sudan", "slug": "sudan", "id": 6},
            "modified_date": "2026-05-17T00:00:00Z"}

    class Answer:
        headers = {}

        def __init__(self, body):
            self.body = body

        def read(self):
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _open(req, timeout=None):
        url = req.full_url
        if "/userstories/" in url or "/tasks/" in url:
            return Answer(b'{"description": ""}')
        return Answer(json.dumps([story] if "/userstories?" in url else [task]).encode())

    return _open


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **PLACES_ON)
def test_a_story_and_its_task_are_one_open_item_for_the_person(client, person_signed_in):
    """The story is replaced by its task in the read, so the person who holds
    both is counted once."""
    from dashboard import board
    me = "Aya Almadhon"
    with mock.patch.object(board.urllib.request, "urlopen", _the_board_answers(me, me)), \
            mock.patch.object(nav, "stale_cases", return_value=[]), \
            mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    notes = {t["label"]: t.get("note", "") for t in got}
    assert notes["Task board"] == "1 open for you"


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", **PLACES_ON)
def test_a_story_nobody_is_on_counts_for_nobody(client, person_signed_in):
    from dashboard import board
    with mock.patch.object(board.urllib.request, "urlopen", _the_board_answers(None, "Someone Else")), \
            mock.patch.object(nav, "stale_cases", return_value=[]), \
            mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    assert {t["label"]: t.get("note", "") for t in got}["Task board"] == ""


@override_settings(VOLKIT_TASK_BOARD_PROJECT="6", VOLKIT_TASK_BOARD_TAG="", **PLACES_ON)
def test_untagged_items_count_when_no_tag_is_set(client, person_signed_in):
    """With no tag, the projects decide: an open item of a listed project that
    is the person's counts, and a story with its task counts once."""
    from dashboard import board
    me = "Aya Almadhon"
    with mock.patch.object(board.urllib.request, "urlopen", _the_board_answers(me, me, tags=())), \
            mock.patch.object(nav, "stale_cases", return_value=[]), \
            mock.patch.object(nav, "team_for", return_value=None):
        got = client.get("/api/nav/").json()["tools"]
    assert {t["label"]: t.get("note", "") for t in got}["Task board"] == "1 open for you"


# --- the editors' links, in the account menu --------------------------------

def _open_and_issued(person):
    from django.utils import timezone

    from dashboard.models import Certificate, CertificateRequest
    cert = Certificate.objects.create(name="C", slug="c", tasks_required=1)
    from django.contrib.auth import get_user_model
    users = [get_user_model().objects.create_user(username=f"u{i}@example.com", email=f"u{i}@example.com")
             for i in range(3)]
    CertificateRequest.objects.create(user=users[0], certificate=cert)
    CertificateRequest.objects.create(user=users[1], certificate=cert)
    CertificateRequest.objects.create(user=users[2], certificate=cert, issued_at=timezone.now(),
                                      link="https://example.org/c")


def _links(client):
    with mock.patch.object(nav, "team_for", return_value=None):
        return client.get("/api/nav/").json()["me"]["links"]


def test_a_volunteer_gets_no_links(client, person):
    client.force_login(person)
    assert _links(client) == []


def test_a_signed_out_request_answers_as_before(client):
    got = client.get("/api/nav/").json()
    assert got["me"] is None and got["places"] == []


def test_staff_get_their_pages_in_the_list_s_order_with_the_open_requests_counted(client, editor):
    _open_and_issued(editor)
    client.force_login(editor)
    assert _links(client) == [
        {"label": "Volunteer numbers", "url": "http://testserver/people/progress/"},
        {"label": "Finished tasks", "url": "http://testserver/tasks/completions/"},
        {"label": "Certificate requests", "url": "http://testserver/certificates/requests/", "count": 2},
        {"label": "Add people", "url": "http://testserver/people/"},
    ]


def test_a_superuser_also_gets_account_deletions_and_the_admin_last(client, db):
    from django.contrib.auth import get_user_model
    boss = get_user_model().objects.create_superuser("boss", "boss@example.com", "x")
    client.force_login(boss)
    assert [x["label"] for x in _links(client)] == [
        "Volunteer numbers", "Finished tasks", "Certificate requests", "Add people",
        "Account deletions", "Django admin"]


def test_staff_without_dashboard_permissions_get_no_admin_link(client, editor):
    client.force_login(editor)
    assert "Django admin" not in [x["label"] for x in _links(client)]


def test_a_group_with_a_dashboard_permission_brings_the_admin_link(client, editor):
    from django.contrib.auth.models import Group, Permission
    group = Group.objects.create(name="Certificate editors")
    group.permissions.add(Permission.objects.get(codename="view_certificate"))
    editor.groups.add(group)
    client.force_login(editor)
    assert _links(client)[-1] == {"label": "Django admin", "url": "http://testserver/admin/"}


def test_a_superuser_gets_the_admin_link(client, editor):
    editor.is_superuser = True
    editor.save()
    client.force_login(editor)
    assert _links(client)[-1]["label"] == "Django admin"


def test_the_waiting_requests_are_not_counted_for_a_volunteer(client, person):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    client.force_login(person)
    with CaptureQueriesContext(connection) as seen:
        _links(client)
    # The bell reads the person's own requests; the staff's count of open ones is a COUNT.
    assert not [q for q in seen if "COUNT" in q["sql"] and "dashboard_certificaterequest" in q["sql"]]


# --- the person's own page of what is kept ----------------------------------

def _me(client):
    with mock.patch.object(nav, "team_for", return_value=None):
        return client.get("/api/nav/").json()["me"]


def test_everyone_signed_in_gets_the_address_of_their_data_page(client, person, django_user_model):
    client.force_login(person)
    assert _me(client)["data_url"] == "http://testserver/me/data/"
    staff = django_user_model.objects.create_user("st@example.com", "st@example.com", is_staff=True)
    client.force_login(staff)
    me = _me(client)
    assert me["data_url"] == "http://testserver/me/data/" and me["links"]


def test_the_data_address_is_added_and_nothing_is_renamed_or_removed(client, person):
    client.force_login(person)
    assert {"name", "since", "links", "points", "unread", "data_url"} <= set(_me(client))


def test_signed_out_has_no_data_address(client, db):
    assert client.get("/api/nav/").json()["me"] is None
