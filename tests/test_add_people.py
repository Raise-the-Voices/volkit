"""Adding people from the command line: the same work as /people/, said in a
shell. The command has its own rules, and they are held here."""

from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError

from dashboard import people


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
    def __init__(self):
        self.created = []

    def __call__(self, service, method, *args, **kw):
        if method == "authenticate":
            return 7
        model, meth, a = args[3], args[4], args[5]
        if meth == "check_object_reference":
            return [a[1], hash(a[1]) % 100]
        if model == "res.users" and meth == "search_read":
            return []
        if model == "res.partner":
            return []
        if meth == "create":
            self.created.append(a[0])
            return 99
        raise AssertionError((model, meth))


class FakeBoard:
    def __init__(self):
        self.sent = []

    def __call__(self, method, path, payload=None, **kw):
        self.sent.append((method, path, payload))
        if path.startswith("/api/v1/projects/by_slug"):
            return {"id": 6}
        if path.startswith("/api/v1/memberships?"):
            return []
        if path.startswith("/api/v1/roles"):
            return [{"id": 1, "name": "Owner"}, {"id": 2, "name": "Volunteer"}]
        return {}


def run(*args, **opts):
    """Run the command and say what it wrote."""
    out = StringIO()
    err = StringIO()
    call_command("add_people", *args, stdout=out, stderr=err, **opts)
    return out.getvalue(), err.getvalue()


def test_a_person_is_added(db, places, monkeypatch):
    monkeypatch.setattr(people, "_rpc", FakeCRM())
    monkeypatch.setattr(people, "_taiga", FakeBoard())
    out, _ = run("v@example.org")
    assert "VolKit ok: added" in out
    assert "CRM ok: added" in out
    assert "Task board ok: added as Volunteer" in out
    assert get_user_model().objects.filter(email="v@example.org").exists()


def test_the_admin_flag_makes_them_staff(db, places, monkeypatch):
    monkeypatch.setattr(people, "_rpc", FakeCRM())
    monkeypatch.setattr(people, "_taiga", FakeBoard())
    run("v@example.org", "--admin")
    assert get_user_model().objects.get(email="v@example.org").is_staff


def test_a_dry_run_changes_nothing(db, places, monkeypatch):
    """A dry run says what would happen and leaves everything as it was."""
    crm, board = FakeCRM(), FakeBoard()
    monkeypatch.setattr(people, "_rpc", crm)
    monkeypatch.setattr(people, "_taiga", board)
    out, _ = run("v@example.org", "--dry-run")
    assert "would be added" in out
    assert not get_user_model().objects.filter(email="v@example.org").exists()
    assert not crm.created
    assert not board.sent


def test_a_dry_run_says_the_admin_too(db, places, monkeypatch):
    monkeypatch.setattr(people, "_rpc", FakeCRM())
    monkeypatch.setattr(people, "_taiga", FakeBoard())
    out, _ = run("v@example.org", "--admin", "--dry-run")
    assert "as an admin" in out


def test_a_place_can_be_left_out(db, places, monkeypatch):
    crm, board = FakeCRM(), FakeBoard()
    monkeypatch.setattr(people, "_rpc", crm)
    monkeypatch.setattr(people, "_taiga", board)
    out, _ = run("v@example.org", "--no-crm")
    assert "CRM" not in out
    assert not crm.created
    assert get_user_model().objects.filter(email="v@example.org").exists()


def test_the_board_can_be_left_out(db, places, monkeypatch):
    crm, board = FakeCRM(), FakeBoard()
    monkeypatch.setattr(people, "_rpc", crm)
    monkeypatch.setattr(people, "_taiga", board)
    out, _ = run("v@example.org", "--no-board")
    assert "Task board" not in out
    assert not board.sent


def test_a_bad_address_does_not_hold_up_the_good_ones(db, places, monkeypatch):
    """One bad address is not a reason to hold up the rest: the page at
    /people/ does the same."""
    monkeypatch.setattr(people, "_rpc", FakeCRM())
    monkeypatch.setattr(people, "_taiga", FakeBoard())
    out, err = run("v@example.org", "nope")
    assert "not an email, not added: nope" in err
    assert get_user_model().objects.filter(email="v@example.org").exists()


def test_too_many_addresses_are_refused(db, places):
    many = " ".join(f"a{i}@example.org" for i in range(people.BATCH_LIMIT + 1))
    with pytest.raises(CommandError):
        call_command("add_people", many, stdout=StringIO(), stderr=StringIO())


def test_a_place_that_fails_says_so(db, places, monkeypatch):
    def down(*a, **k):
        raise OSError("connection refused")
    monkeypatch.setattr(people, "_rpc", down)
    monkeypatch.setattr(people, "_taiga", FakeBoard())
    with pytest.raises(CommandError):
        call_command("add_people", "v@example.org", stdout=StringIO(), stderr=StringIO())
    # The account was still made: one place down is not the whole add.
    assert get_user_model().objects.filter(email="v@example.org").exists()


def test_the_command_asks_once_what_is_the_same_for_everyone(db, places, monkeypatch):
    board = FakeBoard()
    monkeypatch.setattr(people, "_rpc", FakeCRM())
    monkeypatch.setattr(people, "_taiga", board)
    run("a@example.org", "b@example.org")
    assert [s[0] for s in board.sent] == ["GET", "GET", "GET", "POST", "POST"]
