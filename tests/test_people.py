"""Adding people: one email, and the person is known here, in the CRM and on the
task board. An admin (staff) adds; a volunteer cannot."""

import io
import json
import re
import threading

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

    def __call__(self, service, method, *args, **kw):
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

    def __call__(self, method, path, payload=None, **kw):
        self.sent.append((method, path, payload))
        if path.startswith("/api/v1/projects/by_slug"):
            return {"id": 6}
        if path.startswith("/api/v1/memberships?"):
            return self.members
        if path.startswith("/api/v1/roles"):
            return [{"id": 1, "name": "Owner"}, {"id": 2, "name": "Volunteer"}]
        return {}


def test_emails_are_split_and_checked():
    good, bad, over = people.parse_emails("A@x.org, b@y.org\n\nnot-an-email a@x.org")
    assert good == ["a@x.org", "b@y.org"]
    assert bad == ["not-an-email"]
    assert over == []


def test_more_than_the_limit_is_not_taken():
    """A page of names is a page of names; a thousand is a script."""
    text = " ".join(f"a{i}@example.org" for i in range(people.BATCH_LIMIT + 5))
    good, bad, over = people.parse_emails(text)
    assert len(good) == people.BATCH_LIMIT
    assert len(over) == 5
    # They are real addresses that did not go in, not addresses that were
    # never one: the page says which.
    assert bad == []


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


def test_this_app_down_the_others_still_happen(db, places, monkeypatch):
    """This app is a place like any other: if it is down, it is named, and the
    others still happen."""
    def down(*a, **k):
        raise OSError("the database is away")
    monkeypatch.setattr(people, "_account", down)
    monkeypatch.setattr(people, "_rpc", FakeCRM())
    monkeypatch.setattr(people, "_taiga", FakeBoard())
    steps = people.add_person("v@example.org")
    assert [(s.place, s.ok) for s in steps] == [("VolKit", False), ("CRM", True), ("Task board", True)]
    assert "the database is away" in steps[0].said


def test_a_place_can_be_left_out(db, places, monkeypatch):
    crm, board = FakeCRM(), FakeBoard()
    monkeypatch.setattr(people, "_rpc", crm)
    monkeypatch.setattr(people, "_taiga", board)
    steps = people.add_person("v@example.org", skip_crm=True)
    assert [s.place for s in steps] == ["VolKit", "Task board"]
    assert not crm.created
    assert get_user_model().objects.filter(email="v@example.org").exists()


def test_the_roster_is_let_go_after_a_board_add(db, places, monkeypatch):
    """The board changed, so the copy this app holds is the old one, and is
    let go: the team card must not show a roster that has gone stale."""
    from django.core.cache import cache
    from dashboard import team
    cache.set(team._cache_key("v@example.org"), {"members": []})
    monkeypatch.setattr(people, "_rpc", FakeCRM())
    monkeypatch.setattr(people, "_taiga", FakeBoard())
    people.add_person("v@example.org")
    assert cache.get(team._cache_key("v@example.org")) is None


# --- the account, and the sign-in that claims it -----------------------------


def test_the_account_makes_the_person_able_to_sign_in(db):
    """The account is what the sign-in claims: without it the person would
    get a second, unrelated account on their first sign-in."""
    people.ensure_account("v@example.org")
    user, _ = Callback().get_or_create_user(
        {"sub": "1", "email": "v@example.org", "email_verified": True})
    assert user.email == "v@example.org"
    # One account, not two.
    assert get_user_model().objects.filter(email="v@example.org").count() == 1


def test_the_account_has_no_password(db):
    """The only way in is the sign-in."""
    people.ensure_account("v@example.org")
    assert not get_user_model().objects.get(email="v@example.org").has_usable_password()


def test_the_account_is_made_once(db):
    people.ensure_account("v@example.org")
    step = people.ensure_account("v@example.org")
    assert step.ok and step.said == "already here"
    assert get_user_model().objects.filter(email="v@example.org").count() == 1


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


def test_over_the_limit_is_said_as_what_it_is(client, admin):
    """The addresses over the limit are real addresses that did not go in.
    They are not addresses that were never one."""
    many = "\n".join(f"a{i}@example.org" for i in range(people.BATCH_LIMIT + 2))
    client.force_login(admin)
    r = client.post(PAGE, {"emails": many})
    body = r.content.decode()
    assert r.status_code == 200
    assert "Over the limit of 50, not added" in body
    assert "Not an email" not in body
    assert get_user_model().objects.filter(email__startswith="a").count() == people.BATCH_LIMIT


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


# --- the project new members are added to ---------------------------------------

def _added_to(board):
    """The project a POST of a membership named."""
    post = [s for s in board.sent if s[0] == "POST"][0]
    return post[2]["project"]


def test_one_project_in_the_list_is_the_one_members_are_added_to(db, places, settings, monkeypatch):
    """A deployment that shows one project's work adds members to it, as it
    always did."""
    settings.VOLKIT_TASK_BOARD_PROJECT = " 6 ,"
    settings.VOLKIT_TASK_BOARD_MEMBERS_PROJECT = ""
    board = FakeBoard()
    monkeypatch.setattr(people, "_taiga", board)
    monkeypatch.setattr(people, "_crm", lambda *a, **k: "added")
    steps = people.add_person("v@example.org", False)
    assert ("Task board", True) in [(s.place, s.ok) for s in steps]
    assert _added_to(board) == 6


def test_several_projects_and_no_members_project_leaves_the_board_out(db, places, settings, monkeypatch):
    """This app does not guess which of several projects is the one."""
    settings.VOLKIT_TASK_BOARD_PROJECT = "6,8,10"
    settings.VOLKIT_TASK_BOARD_MEMBERS_PROJECT = ""
    board = FakeBoard()
    monkeypatch.setattr(people, "_taiga", board)
    monkeypatch.setattr(people, "_crm", lambda *a, **k: "added")
    assert people.members_project() == ""
    assert people.board_on() is False
    steps = people.add_person("v@example.org", False)
    assert [s.place for s in steps] == ["VolKit", "CRM"]
    assert board.sent == []


def test_a_members_project_given_by_its_number_is_used_among_several(db, places, settings, monkeypatch):
    settings.VOLKIT_TASK_BOARD_PROJECT = "6,8,10"
    settings.VOLKIT_TASK_BOARD_MEMBERS_PROJECT = "8"
    board = FakeBoard()
    monkeypatch.setattr(people, "_taiga", board)
    monkeypatch.setattr(people, "_crm", lambda *a, **k: "added")
    people.add_person("v@example.org", False)
    assert _added_to(board) == 8


def test_a_members_project_given_by_its_slug_is_looked_up(db, places, settings, monkeypatch):
    settings.VOLKIT_TASK_BOARD_PROJECT = "6,8"
    settings.VOLKIT_TASK_BOARD_MEMBERS_PROJECT = "sudan"
    board = FakeBoard()
    monkeypatch.setattr(people, "_taiga", board)
    monkeypatch.setattr(people, "_crm", lambda *a, **k: "added")
    people.add_person("v@example.org", False)
    assert any("by_slug" in s[1] and "slug=sudan" in s[1] for s in board.sent)
    assert _added_to(board) == 6


def test_the_members_project_wins_over_a_single_entry(db, places, settings):
    settings.VOLKIT_TASK_BOARD_PROJECT = "6"
    settings.VOLKIT_TASK_BOARD_MEMBERS_PROJECT = " 9 "
    assert people.members_project() == "9"


def test_no_project_at_all_leaves_the_board_out(db, places, settings):
    settings.VOLKIT_TASK_BOARD_PROJECT = ""
    settings.VOLKIT_TASK_BOARD_MEMBERS_PROJECT = ""
    assert people.members_project() == ""
    assert people.board_on() is False


def test_the_team_card_and_the_members_write_do_not_read_the_project_setting():
    """The board decides the project on its side for these two: nothing here
    names it, so a list of projects changes nothing for them."""
    from pathlib import Path
    root = Path(people.__file__).parent
    for name in ("members.py", "team.py"):
        text = (root / name).read_text()
        assert "VOLKIT_TASK_BOARD_PROJECT" not in text
        assert "VOLKIT_TASK_BOARD_MEMBERS_PROJECT" not in text


# --- The message to send, and the warning about the exact email ---

def _messages(body):
    """The text of each read-only message box on the page."""
    import html
    import re
    return [html.unescape(m) for m in re.findall(r'<textarea class="people-message"[^>]*>(.*?)</textarea>', body, re.S)]


def test_a_new_person_gets_a_message_with_the_link_and_the_exact_email(client, admin):
    client.force_login(admin)
    body = client.post(PAGE, {"emails": "new@example.invalid"}).content.decode()
    [message] = _messages(body)
    assert "new@example.invalid" in message
    assert "http://testserver/" in message
    assert "VolKit" in message
    assert "different email" in message and "separate account" in message


def test_a_person_already_here_gets_the_message_too(client, admin):
    get_user_model().objects.create_user(username="here", email="here@example.invalid")
    client.force_login(admin)
    body = client.post(PAGE, {"emails": "here@example.invalid"}).content.decode()
    assert "VolKit: already here" in body
    [message] = _messages(body)
    assert "here@example.invalid" in message


def test_each_added_person_has_their_own_message(client, admin):
    client.force_login(admin)
    body = client.post(PAGE, {"emails": "a@example.invalid\nb@example.invalid"}).content.decode()
    first, second = _messages(body)
    assert "a@example.invalid" in first and "b@example.invalid" not in first
    assert "b@example.invalid" in second


def test_no_message_when_the_account_could_not_be_made(client, admin, monkeypatch):
    monkeypatch.setattr(people, "_account", lambda email, admin: (_ for _ in ()).throw(RuntimeError("down")))
    client.force_login(admin)
    body = client.post(PAGE, {"emails": "x@example.invalid"}).content.decode()
    assert "VolKit: down" in body
    assert _messages(body) == []


def test_no_message_before_anyone_is_added(client, admin):
    client.force_login(admin)
    assert _messages(client.get(PAGE).content.decode()) == []


def test_the_message_says_nothing_about_places_that_are_off_or_on(client, admin, places, monkeypatch):
    monkeypatch.setattr(people, "_crm", lambda *a: "added")
    monkeypatch.setattr(people, "_board", lambda *a: "added as Volunteer")
    client.force_login(admin)
    [message] = _messages(client.post(PAGE, {"emails": "y@example.invalid"}).content.decode())
    for word in ("CRM", "Elm", "Odoo", "Taiga", "task board"):
        assert word.lower() not in message.lower()


def test_the_message_link_is_the_one_in_the_lede_on_the_request_host(client, admin):
    client.force_login(admin)
    body = client.post(PAGE, {"emails": "z@example.invalid"}).content.decode()
    [message] = _messages(body)
    assert 'href="http://testserver/"' in body
    assert "Open http://testserver/ and" in message


def test_the_message_link_is_the_public_url_when_it_is_set(client, admin, settings):
    settings.VOLKIT_PUBLIC_URL = "https://vols.example.invalid"
    client.force_login(admin)
    body = client.post(PAGE, {"emails": "z@example.invalid"}).content.decode()
    [message] = _messages(body)
    assert 'href="https://vols.example.invalid/"' in body
    assert "Open https://vols.example.invalid/ and" in message
    assert "testserver" not in message


def test_the_lede_warns_about_the_exact_email(client, admin):
    client.force_login(admin)
    body = client.get(PAGE).content.decode()
    assert "exact email" in body
    assert people.EXACT_EMAIL in body


def test_the_message_uses_the_site_name(client, admin, settings):
    settings.SITE_NAME = "Our Place"
    client.force_login(admin)
    [message] = _messages(client.post(PAGE, {"emails": "s@example.invalid"}).content.decode())
    assert "added to Our Place" in message


# --- The way back, and who may be here ---

def test_the_page_has_a_way_back_to_the_dashboard(client, admin):
    client.force_login(admin)
    body = client.get(PAGE).content.decode()
    assert 'class="people-back" href="/"' in body
    assert "Back to the dashboard" in body


def test_a_volunteer_is_refused_and_sees_no_page(client, person):
    client.force_login(person)
    r = client.get(PAGE)
    assert r.status_code == 403
    # The refused page has the way back; the page itself is not there.
    body = r.content.decode()
    assert "Back to the dashboard" in body
    assert "Add people" not in body and "people-form" not in body


# --- Who can make an admin ---

def test_staff_who_are_not_superusers_have_no_admin_checkbox(client, admin):
    client.force_login(admin)
    page = client.get("/people/").content.decode()
    assert 'name="admin"' not in page and "They are added as volunteers" in page


def test_a_post_for_an_admin_from_other_staff_is_refused_and_adds_nobody(client, admin):
    User = get_user_model()
    volunteer = User.objects.create_user(username="v@example.org", email="v@example.org")
    client.force_login(admin)
    answer = client.post("/people/", {"emails": "new@example.org\nv@example.org", "admin": "on"})
    assert answer.status_code == 403
    assert not User.objects.filter(email="new@example.org").exists()
    volunteer.refresh_from_db()
    assert not volunteer.is_staff


def test_other_staff_still_add_volunteers(client, admin):
    client.force_login(admin)
    assert client.post("/people/", {"emails": "new@example.org"}).status_code == 200
    assert not get_user_model().objects.get(email="new@example.org").is_staff


def test_a_superuser_makes_an_admin_who_is_not_a_superuser(client, db):
    root = get_user_model().objects.create_superuser("root", "root@example.org", "x")
    client.force_login(root)
    assert 'name="admin"' in client.get("/people/").content.decode()
    client.post("/people/", {"emails": "new@example.org", "admin": "on"})
    made = get_user_model().objects.get(email="new@example.org")
    assert made.is_staff and not made.is_superuser


# --- Many people in one go: gunicorn kills a request at 30 seconds ---

class SlowPlaces:
    """The CRM and the board behind urllib, on a clock of their own. Every request takes
    `seconds`, or as long as it was given when that is shorter: then it times out."""

    def __init__(self, monkeypatch, seconds, down=()):
        self.now, self.seconds, self.down = 1000.0, seconds, down
        self.asked, self.waits = [], []
        self.crm, self.board = FakeCRM(), FakeBoard()
        monkeypatch.setattr("time.monotonic", lambda: self.now)
        monkeypatch.setattr(people.urllib.request, "urlopen", self.open_crm)
        monkeypatch.setattr(people, "open_secret", self.open_board)

    def take(self, place, timeout):
        seconds = 1000 if place in self.down else self.seconds
        self.waits.append(timeout)
        self.now += min(seconds, timeout)
        if seconds > timeout:
            raise TimeoutError("timed out")

    def open_crm(self, req, timeout):
        asked = json.loads(req.data)["params"]
        name = asked["method"] if asked["method"] == "authenticate" else asked["args"][4]
        self.asked.append(("crm", name))
        self.take("crm", timeout)
        return io.StringIO(json.dumps({"result": self.crm(asked["service"], asked["method"], *asked["args"])}))

    def open_board(self, req, timeout):
        path = req.full_url.removeprefix("http://board.example")
        self.asked.append(("board", f"{req.get_method()} {path.split('?')[0]}"))
        self.take("board", timeout)
        return io.StringIO(json.dumps(self.board(req.get_method(), path)))

    def times(self, *what):
        return self.asked.count(what)


@pytest.fixture
def root(client, db):
    user = get_user_model().objects.create_superuser("root", "root@example.org", "x")
    client.force_login(user)
    return user


def _box(body):
    """What is in the page's own text box."""
    return re.search(r'<textarea id="people-emails"[^>]*>(.*?)</textarea>', body, re.S).group(1).split()


def _many(n):
    return [f"n{i}@example.org" for i in range(n)]


def test_what_is_the_same_for_everyone_is_asked_once(client, root, places, monkeypatch):
    slow = SlowPlaces(monkeypatch, 0)
    body = client.post(PAGE, {"emails": "\n".join(_many(50))}).content.decode()
    assert body.count("Task board: added as Volunteer") == 50 and body.count("CRM: added") == 50
    assert slow.times("crm", "authenticate") == 1
    assert slow.times("crm", "check_object_reference") == 2
    for path in ("projects/by_slug", "memberships", "roles"):
        assert slow.times("board", f"GET /api/v1/{path}") == 1
    assert slow.times("board", "POST /api/v1/memberships") == 50
    assert "not added yet" not in body and _box(body) == []


@pytest.mark.parametrize("seconds, down", [
    (0.9, ()), (2, ()), (4.9, ()), (6, ()), (0.4, ("crm",)), (0.4, ("board",)), (0, ("crm", "board"))])
def test_a_page_of_people_always_ends_before_the_server_kills_it(client, root, places, monkeypatch, seconds, down):
    slow = SlowPlaces(monkeypatch, seconds, down)
    began = slow.now
    emails = _many(50)
    body = client.post(PAGE, {"emails": "\n".join(emails)}).content.decode()
    assert slow.now - began <= 26
    # Everyone is either in the results or back in the box, and nobody is in both.
    done = re.findall(r'<span class="people-who">(.*?)</span>', body)
    assert done and done + _box(body) == emails
    accounts = get_user_model().objects.filter(email__startswith="n")
    assert accounts.count() == len(done)


def test_who_is_not_started_is_said_and_put_back(client, root, places, monkeypatch):
    slow = SlowPlaces(monkeypatch, 1)
    emails = _many(12)
    body = client.post(PAGE, {"emails": "\n".join(emails), "admin": "on"}).content.decode()
    left = _box(body)
    assert 0 < len(left) < 12 and left == emails[-len(left):]
    assert f"{len(left)} people are not added yet" in body
    # They were to be admins, and pressing Add again must not make them volunteers.
    assert re.search(r'name="admin" checked', body)
    slow.seconds = 0
    body = client.post(PAGE, {"emails": "\n".join(left), "admin": "on"}).content.decode()
    assert "not added yet" not in body and _box(body) == [] and "checked" not in body
    assert get_user_model().objects.filter(email__in=emails, is_staff=True).count() == 12


def test_the_other_addresses_still_in_the_box_are_kept_beside_those_left(client, root, places, monkeypatch):
    SlowPlaces(monkeypatch, 1)
    body = client.post(PAGE, {"emails": "\n".join(["nope", *_many(52)])}).content.decode()
    assert "Not an email, not added: nope" in body and "Over the limit of 50" in body
    assert _box(body)[-3:] == ["n50@example.org", "n51@example.org", "nope"]


def test_other_staff_get_the_addresses_back_with_no_admin_box(client, admin, places, monkeypatch):
    SlowPlaces(monkeypatch, 1)
    client.force_login(admin)
    body = client.post(PAGE, {"emails": "\n".join(_many(12))}).content.decode()
    assert _box(body) and 'name="admin"' not in body


def test_a_place_that_is_down_is_waited_for_once_and_named_for_everyone(client, root, places, monkeypatch):
    slow = SlowPlaces(monkeypatch, 0, down=("crm", "board"))
    body = client.post(PAGE, {"emails": "\n".join(_many(50))}).content.decode()
    assert len(slow.asked) == 2
    assert body.count("CRM: no answer in time") == 50 and body.count("Task board: no answer in time") == 50
    assert get_user_model().objects.filter(email__startswith="n").count() == 50


def test_no_answer_is_waited_for_longer_than_what_is_left(monkeypatch):
    now = [0.0]
    monkeypatch.setattr("time.monotonic", lambda: now[0])
    batch = people.Batch(20)
    waits = []
    for now[0] in (0, 17, 19.9, 23):
        waits.append(batch.wait())
    assert waits == [5, 3, 1, 1]
    now[0] = 24
    with pytest.raises(TimeoutError):
        batch.wait()
    # The command line has no limit but each answer's own.
    assert people.Batch().wait() == people.TIMEOUT and not people.Batch().over()


def test_someone_added_earlier_in_the_batch_is_on_the_list(db, places, monkeypatch):
    board = FakeBoard()
    monkeypatch.setattr(people, "_rpc", FakeCRM())
    monkeypatch.setattr(people, "_taiga", board)
    batch = people.Batch()
    said = [people.add_person("v@example.org", batch=batch)[2].said for _ in range(2)]
    assert said == ["added as Volunteer", "already a member"]
    assert len([s for s in board.sent if s[0] == "POST"]) == 1


def test_an_answer_that_trickles_in_is_given_up_on():
    """urllib's timeout is for each read; this one is for all of it."""
    never = threading.Event()
    with pytest.raises(TimeoutError, match="no answer in time"):
        people._answer(0.01, never.wait)
    never.set()
