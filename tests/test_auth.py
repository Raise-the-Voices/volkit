"""The sign-in: linking an account by a verified email, and where it sends you."""

from django.test import override_settings

from dashboard.auth import person_for, safe_next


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


@override_settings(EMBED_ORIGINS=["https://crm.example"])
def test_after_sign_in_only_known_places(rf):
    req = rf.get("/", HTTP_HOST="dashboard.example")
    assert safe_next(req, "/d/home/") == "/d/home/"
    assert safe_next(req, "https://crm.example/items") == "https://crm.example/items"
    assert safe_next(req, "https://evil.example/") == "/"
