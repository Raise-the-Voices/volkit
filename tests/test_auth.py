"""The sign-in: linking an account by a verified email, and where it sends you."""

import pytest
from django.core.cache import cache
from django.test import override_settings

from dashboard import team
from dashboard.auth import person_for, safe_next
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
