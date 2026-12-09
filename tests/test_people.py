"""Adding people: one email, and the person is known here, in the CRM and on the
task board. An admin (staff) adds; a volunteer cannot."""

import pytest
from django.contrib.auth import get_user_model

from dashboard import people
from dashboard.auth import Callback

PAGE = "/people/"


@pytest.fixture
def admin(db):
    return get_user_model().objects.create_user(username="c@example.org", email="c@example.org", is_staff=True)


@pytest.fixture
def places(settings):
    settings.VOLKIT_CRM_URL = "http://crm.example"
    settings.VOLKIT_CRM_DB = "rtv"
    settings.VOLKIT_CRM_USER = "volkit"
    settings.VOLKIT_CRM_KEY = "k"
    settings.VOLKIT_TASK_BOARD_URL = "http://board.example"
    settings.VOLKIT_TASK_BOARD_PROJECT = "rtv"
    settings.VOLKIT_TASK_BOARD_AUTH = "Bearer t"
    settings.VOLKIT_TASK_BOARD_ROLE = "Volunteer"


class FakeCRM:
    def __init__(self, users=()):
        self.users = list(users)
        self.created, self.written = [], []

    def __call__(self, service, method, *args):
        if method == "authenticate":
            return 7
        model, meth, a = args[3], args[4], args[5]
        if meth == "check_object_reference":
            return [a[1], hash(a[1]) % 100]
        if model == "res.users" and meth == "search_read":
            return [u for u in self.users if u["login"] == a[0][0][2]]
        if model == "res.partner":
            return []
        if meth == "create":
            self.created.append(a[0])
            return 99
        if meth == "write":
            self.written.append(a)
            return True
        raise AssertionError((model, meth))


class FakeBoard:
    def __init__(self, members=()):
        self.members = list(members)
        self.sent = []

    def __call__(self, method, path, payload=None):
        self.sent.append((method, path, payload))
        if path.startswith("/api/v1/projects/by_slug"):
            return {"id": 6}
        if path.startswith("/api/v1/memberships?"):
            return self.members
        if path.startswith("/api/v1/roles"):
            return [{"id": 1, "name": "Owner"}, {"id": 2, "name": "Volunteer"}]
        return {}


def test_emails_are_split_and_checked():
    good, bad = people.parse_emails("A@x.org, b@y.org\n\nnot-an-email a@x.org")
    assert good == ["a@x.org", "b@y.org"]
    assert bad == ["not-an-email"]


def test_with_no_places_set_only_this_app(db):
    steps = people.add_person("n@example.org")
    assert [(s.place, s.ok) for s in steps] == [("VolKit", True)]
    user = get_user_model().objects.get(email="n@example.org")
    assert not user.is_staff and not user.has_usable_password()


def test_everywhere(db, places, monkeypatch):
    crm, board = FakeCRM(), FakeBoard()
    monkeypatch.setattr(people, "_rpc", crm)
    monkeypatch.setattr(people, "_taiga", board)
    steps = people.add_person("N@example.org", admin=True)
    assert [(s.place, s.ok) for s in steps] == [("VolKit", True), ("CRM", True), ("Task board", True)]
    assert get_user_model().objects.get(email="n@example.org").is_staff
    assert crm.created[0]["login"] == "n@example.org"
    assert len(crm.created[0]["groups_id"]) == 4  # user, all leads, sales admin, access rights
    post = [s for s in board.sent if s[0] == "POST"][0]
    assert post[2] == {"project": 6, "role": 2, "username": "n@example.org", "is_admin": True}


def test_a_volunteer_gets_no_admin_groups(db, places, monkeypatch):
    crm = FakeCRM()
    monkeypatch.setattr(people, "_rpc", crm)
    monkeypatch.setattr(people, "_taiga", FakeBoard())
    people.add_person("v@example.org")
    assert len(crm.created[0]["groups_id"]) == 2


def test_added_twice_changes_nothing(db, places, monkeypatch):
    crm = FakeCRM([{"id": 5, "login": "v@example.org", "active": True}])
    board = FakeBoard([{"id": 3, "user_email": "v@example.org", "is_admin": False}])
    monkeypatch.setattr(people, "_rpc", crm)
    monkeypatch.setattr(people, "_taiga", board)
    people.add_person("v@example.org")
    steps = people.add_person("v@example.org")
    assert [s.said for s in steps] == ["already here", "already a user", "already a member"]
    assert not crm.created
    assert not [s for s in board.sent if s[0] in ("POST", "PATCH")]


def test_turned_off_in_the_crm_stays_off(db, places, monkeypatch):
    monkeypatch.setattr(people, "_rpc", FakeCRM([{"id": 5, "login": "v@example.org", "active": False}]))
    monkeypatch.setattr(people, "_taiga", FakeBoard())
    crm = people.add_person("v@example.org")[1]
    assert crm.ok and "left off" in crm.said


def test_one_place_down_the_others_still_happen(db, places, monkeypatch):
    def down(*a, **k):
        raise OSError("connection refused")
    monkeypatch.setattr(people, "_rpc", down)
    monkeypatch.setattr(people, "_taiga", FakeBoard())
    steps = people.add_person("v@example.org")
    assert [(s.place, s.ok) for s in steps] == [("VolKit", True), ("CRM", False), ("Task board", True)]
    assert "connection refused" in steps[1].said


def test_page_is_for_admins_only(client, person):
    client.force_login(person)
    assert client.get(PAGE).status_code == 403
    assert client.post(PAGE, {"emails": "x@example.org"}).status_code == 403
    assert not get_user_model().objects.filter(email="x@example.org").exists()


def test_signed_out_goes_to_sign_in(client, db):
    r = client.get(PAGE)
    assert r.status_code == 302 and r["Location"].startswith("/auth/login/")


def test_admin_adds_and_sees_the_link(client, admin):
    client.force_login(admin)
    r = client.post(PAGE, {"emails": "v@example.org\nnope"})
    body = r.content.decode()
    assert r.status_code == 200
    assert "v@example.org" in body and "VolKit: added" in body
    assert "Not an email, not added: nope" in body
    assert "http://testserver/" in body
    assert get_user_model().objects.filter(email="v@example.org").exists()


def test_admin_emails_become_admins_at_sign_in(db, settings):
    settings.VOLKIT_ADMIN_EMAILS = ["c@example.org"]
    cb = Callback()
    user, _ = cb.get_or_create_user({"sub": "1", "email": "C@example.org", "email_verified": True})
    assert user.is_staff
    other, _ = cb.get_or_create_user({"sub": "2", "email": "c@example.org.evil", "email_verified": True})
    assert not other.is_staff


def test_unverified_admin_email_is_not_an_admin(db, settings):
    settings.VOLKIT_ADMIN_EMAILS = ["c@example.org"]
    user, _ = Callback().get_or_create_user({"sub": "1", "email": "c@example.org", "email_verified": False})
    assert not user.is_staff


def test_nav_shows_add_people_to_admins_only(client, admin, person):
    client.force_login(person)
    assert "Add people" not in [p["label"] for p in client.get("/api/nav/").json()["places"]]
    client.force_login(admin)
    assert "Add people" in [p["label"] for p in client.get("/api/nav/").json()["places"]]
