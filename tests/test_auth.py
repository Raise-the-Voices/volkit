"""The sign-in: linking an account by a verified email, and where it sends you."""

import pytest
from django.contrib.admin.models import DELETION, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.test import override_settings

from dashboard import team
from dashboard.auth import Callback, person_for, safe_next
from dashboard.models import TaskClaim
from dashboard.people import ensure_account


def test_sign_in_links_by_verified_email_then_by_id(person):
    assert person_for({"sub": "7", "email": "A@example.com", "email_verified": True}) == person
    assert person_for({"sub": "7", "email": "changed@example.com"}) == person
    new = person_for({"sub": "8", "email": "b@example.com"})
    assert new != person and not new.has_usable_password()


def test_an_unverified_email_never_takes_over_an_account(person):
    assert person_for({"sub": "9", "email": "a@example.com"}) != person


def test_an_account_already_linked_is_not_linked_again(person):
    person_for({"sub": "7", "email": "a@example.com", "email_verified": True})
    second = person_for({"sub": "10", "email": "a@example.com", "email_verified": True})
    assert second != person and second.username != person.username


def test_an_unverified_email_is_not_stored_and_never_becomes_an_admin(db):
    stranger = person_for({"sub": "11", "email": "boss@example.com"})
    assert stranger.email == "" and "boss" not in stranger.username
    ensure_account("boss@example.com", admin=True)
    stranger.refresh_from_db()
    assert not stranger.is_staff
    boss = person_for({"sub": "12", "email": "boss@example.com", "email_verified": True})
    assert boss != stranger and boss.is_staff


def test_a_later_verified_sign_in_stores_the_email(db):
    first = person_for({"sub": "13", "email": "c@example.com"})
    again = person_for({"sub": "13", "email": "C@example.com", "email_verified": True})
    assert again == first and again.email == "c@example.com"


def test_a_later_sign_in_never_takes_an_email_another_account_has(person):
    other = person_for({"sub": "14", "email": "a@example.com"})
    assert person_for({"sub": "14", "email": "a@example.com", "email_verified": True}) == other
    other.refresh_from_db()
    assert other.email == ""


def test_an_email_changed_at_the_provider_replaces_the_old_one(person):
    person_for({"sub": "7", "email": "a@example.com", "email_verified": True})
    callback = Callback()
    callback.get_or_create_user({"sub": "7", "email": "New@example.com", "email_verified": True})
    person.refresh_from_db()
    assert person.email == "new@example.com" and callback._email_verified is True


@pytest.mark.parametrize("before", ["a@example.com", "a@example.com-2"])
def test_the_username_does_not_keep_the_old_address(person, before):
    person.username = before
    person.set_unusable_password()
    person.save()
    person_for({"sub": "7", "email": "a@example.com", "email_verified": True})
    person_for({"sub": "7", "email": "new@example.com", "email_verified": True})
    person.refresh_from_db()
    assert (person.username, person.email) == ("new@example.com", "new@example.com")


def test_a_username_somebody_signs_in_to_the_admin_with_stays(person):
    person.set_password("typed at the admin")
    person.save()
    person_for({"sub": "7", "email": "a@example.com", "email_verified": True})
    person_for({"sub": "7", "email": "new@example.com", "email_verified": True})
    person.refresh_from_db()
    assert (person.username, person.email) == ("a@example.com", "new@example.com")


def test_the_history_lets_go_of_the_old_address(person):
    """A record that is gone is found by the address alone, which the account no longer says."""
    boss = get_user_model().objects.create_superuser("boss", "boss@example.com", "pw")
    said = LogEntry.objects.create(user=boss, content_type=ContentType.objects.get_for_model(TaskClaim),
                                   object_id="999", object_repr="ana@example.com: Call", action_flag=DELETION)
    for address in ("ana@example.com", "new@example.com"):
        person_for({"sub": "7", "email": address, "email_verified": True})
    said.refresh_from_db()
    assert said.object_repr == "an earlier address: Call"


def test_an_unverified_change_leaves_the_stored_email(person):
    person_for({"sub": "7", "email": "a@example.com", "email_verified": True})
    callback = Callback()
    callback.get_or_create_user({"sub": "7", "email": "new@example.com"})
    person.refresh_from_db()
    assert person.email == "a@example.com" and callback._email_verified is False


def test_an_old_email_is_not_called_verified_when_the_new_one_is_taken(person, other):
    """The new address belongs to another account, so the old one stays; the provider
    verified the new one, not the one this app would look the person up by."""
    person_for({"sub": "7", "email": "a@example.com", "email_verified": True})
    callback = Callback()
    callback.get_or_create_user({"sub": "7", "email": other.email, "email_verified": True})
    person.refresh_from_db()
    assert person.email == "a@example.com" and callback._email_verified is False


@override_settings(EMBED_ORIGINS=["https://crm.example"])
def test_after_sign_in_only_known_places(rf):
    req = rf.get("/", HTTP_HOST="dashboard.example")
    assert safe_next(req, "/d/home/") == "/d/home/"
    assert safe_next(req, "https://crm.example/items") == "https://crm.example/items"
    assert safe_next(req, "https://evil.example/") == "/"


def test_no_email_asks_the_board_for_no_team(settings, monkeypatch):
    settings.VOLKIT_TASK_BOARD_URL = "https://board.example"
    monkeypatch.setattr(team, "_fetch", lambda email: pytest.fail("the board was asked"))
    assert team.team_for("") is None


@pytest.mark.parametrize("answer", [{"team": None}, OSError("down")])
def test_no_team_and_a_failed_read_are_kept(settings, monkeypatch, answer):
    cache.clear()
    settings.VOLKIT_TASK_BOARD_URL = "https://board.example"
    calls = []

    def fetch(email):
        calls.append(email)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(team, "_fetch", fetch)
    assert team.team_for("kept@example.com") is None and team.team_for("kept@example.com") is None
    assert len(calls) == 1


# --- signing out, an account that is switched off, and an address that is not one -------------

def come_back(client, monkeypatch, userinfo):
    """The provider sends the person back: the callback, with its answer already read."""
    def get(self, request):
        user, tokens = self.get_or_create_user(userinfo)
        return self._success(request, tokens)
    monkeypatch.setattr(Callback, "get", get)
    return client.get("/auth/linkedtrust/callback")


def test_after_sign_out_the_sign_in_is_a_page_until_somebody_signs_in(client, person, monkeypatch):
    client.force_login(person)
    assert client.post("/api/logout/", HTTP_X_EMBED="1", HTTP_ORIGIN="http://testserver").status_code == 204
    page = client.get("/auth/login/?signed_out=1")
    assert page.status_code == 200 and "sign out there too" in page.content.decode()
    # The next press of Sign in, by whoever sits there, does not go straight through either.
    assert client.get("/auth/login/?next=/people/").status_code == 200
    come_back(client, monkeypatch, {"sub": "7", "email": "a@example.com", "email_verified": True})
    assert client.session["_auth_user_id"] == str(person.pk) and "signed_out" not in client.session


def test_the_signed_out_address_does_nothing_to_somebody_signed_in(client, person):
    client.force_login(person)
    assert client.get("/auth/login/?signed_out=1")["Location"] == "/"
    assert "signed_out" not in client.session


def test_a_failed_sign_in_keeps_where_the_person_was_going(client, person, monkeypatch):
    client.get("/auth/login/?next=/me/data/")
    failed = client.get("/auth/linkedtrust/callback?error=access_denied")
    assert "error=" in failed["Location"] and client.get(failed["Location"]).status_code == 200
    got = come_back(client, monkeypatch, {"sub": "7", "email": "a@example.com", "email_verified": True})
    assert got["Location"] == "/me/data/"
    # A new visit that names no page goes home.
    client.logout()
    client.get("/auth/login/?next=/me/data/")
    client.get("/auth/login/")
    assert client.session["signin_next"] == "/"


def test_an_account_that_is_switched_off_ends_on_a_page_that_says_so(client, person, monkeypatch):
    person.is_active = False
    person.save()
    got = come_back(client, monkeypatch, {"sub": "7", "email": "a@example.com", "email_verified": True})
    page = client.get(got["Location"])
    assert page.status_code == 200 and "Your account here is switched off" in page.content.decode()
    person.refresh_from_db()
    assert person.last_login is None and not hasattr(person, "milestone") and "_auth_user_id" not in client.session


def test_an_address_that_cannot_be_read_goes_home(client, person):
    client.force_login(person)
    for broken in ("http://[", "//[", "https://[x"):
        assert client.get("/auth/login/", {"next": broken})["Location"] == "/"
