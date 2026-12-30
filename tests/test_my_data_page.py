"""The "Your data" page: who may open it, what it says, and asking for the account to be deleted
and cancelling. The page acts on the signed-in person only."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from dashboard.models import (BoardClaim, Certificate, CertificateRequest, DeletionRequest, OnboardingState,
                              Task, TaskClaim)

PAGE = "/me/data/"


def sign_in(client, user):
    client.force_login(user)
    return client


def a_claim(user, id_="4242", level=""):
    cert = Certificate.objects.create(name="Storyteller", slug=f"s{id_}")
    return CertificateRequest.objects.create(user=user, certificate=cert, level=level,
                                             linkedtrust_claim_id=id_, link=f"https://lt.example/api/share/{id_}",
                                             issued_at="2026-01-02T00:00:00Z")


@pytest.mark.django_db
def test_signed_out_is_sent_to_sign_in_and_back(client):
    got = client.get(PAGE)
    assert got.status_code == 302 and got["Location"].startswith("/auth/login/") and "next=/me/data/" in got["Location"]
    assert client.post(PAGE, {"action": "request", "confirm": "on"}).status_code == 302
    assert not DeletionRequest.objects.exists()


@pytest.mark.parametrize("who", ["volunteer", "staff", "superuser"])
def test_it_opens_for_anyone_signed_in_even_before_onboarding(client, db, who):
    make = {"volunteer": dict(), "staff": dict(is_staff=True), "superuser": dict(is_staff=True, is_superuser=True)}[who]
    user = get_user_model().objects.create_user("w@example.com", "w@example.com", **make)
    assert not OnboardingState.objects.filter(user=user).exists()
    got = sign_in(client, user).get(PAGE)
    assert got.status_code == 200
    html = got.content.decode()
    assert "Download my data" in html and "Delete my account" in html and "w@example.com" in html
    assert got["Cache-Control"] == "no-store"


def test_it_shows_counts_of_what_is_kept(client, started, other):
    task = Task.objects.create(title="T", points=3)
    TaskClaim.objects.create(user=started, task=task, completed_at="2026-01-02T00:00:00Z", points=3)
    TaskClaim.objects.create(user=other, task=Task.objects.create(title="U"))
    BoardClaim.objects.create(user=started, item="board:p:task:1", title="X")
    html = sign_in(client, started).get(PAGE).content.decode()
    assert "1 (1 finished)" in html and "1 (0 finished)" in html
    assert "v@example.com" in html and "s@example.com" not in html


def test_it_is_honest_about_what_is_not_deleted(client, started, settings):
    settings.VOLKIT_PRIVACY_URL = ""
    settings.VOLKIT_CRM_URL = settings.VOLKIT_TASK_BOARD_URL = ""
    html = sign_in(client, started).get(PAGE).content.decode()
    for said in ("An admin reviews your request", "finished tasks and points", "certificate records",
                 "your own words and your shares", "your LinkedTrust account", "Ghost",
                 "stay public unless you choose to withdraw", "Backup copies", "new account with nothing in it"):
        assert said in html
    assert "CRM" not in html and "task board" not in html.lower().split("delete my account")[1]
    assert "days" not in html and ">Privacy<" not in html


def test_the_crm_and_the_board_are_named_only_when_set_up(client, started, monkeypatch):
    monkeypatch.setattr("dashboard.mydata.crm_on", lambda: True)
    monkeypatch.setattr("dashboard.mydata.board_on", lambda: True)
    html = sign_in(client, started).get(PAGE).content.decode()
    assert "your user in the CRM" in html and "your membership of the task board" in html


def test_a_privacy_link_only_when_set(client, started, settings):
    settings.VOLKIT_PRIVACY_URL = "https://site.example/privacy"
    assert 'href="https://site.example/privacy"' in sign_in(client, started).get(PAGE).content.decode()


def test_the_claims_box_shows_only_with_a_public_claim(client, started):
    sign_in(client, started)
    assert 'name="withdraw"' not in client.get(PAGE).content.decode()
    a_claim(started)
    html = client.get(PAGE).content.decode()
    assert 'name="withdraw"' in html and "https://lt.example/api/share/4242" in html
    assert 'name="withdraw" checked' not in html


def test_the_claims_box_is_not_ticked_by_default_and_other_peoples_claims_are_not_shown(client, started, other):
    a_claim(other, "777")
    html = sign_in(client, started).get(PAGE).content.decode()
    assert "777" not in html and 'name="withdraw"' not in html


def test_a_request_is_made_and_the_page_says_so(client, started):
    sign_in(client, started)
    got = client.post(PAGE, {"action": "request", "confirm": "on"}, follow=True)
    row = DeletionRequest.objects.get(user=started)
    assert row.withdraw_claims is False
    html = got.content.decode()
    assert "Your request was sent." in html and "Cancel my request" in html
    assert "stay public" in html and 'name="confirm"' not in html


def test_a_second_request_makes_no_second_row_and_fails_nowhere(client, started):
    sign_in(client, started)
    client.post(PAGE, {"action": "request", "confirm": "on", "withdraw": "on"})
    got = client.post(PAGE, {"action": "request", "confirm": "on"}, follow=True)
    assert got.status_code == 200 and DeletionRequest.objects.count() == 1
    assert "already sent" in got.content.decode()


def test_a_request_without_the_confirmation_makes_nothing_and_says_why(client, started):
    got = sign_in(client, started).post(PAGE, {"action": "request"})
    assert got.status_code == 400 and not DeletionRequest.objects.exists()
    assert "Tick the box" in got.content.decode()


def test_the_withdraw_choice_is_kept_only_when_there_are_claims(client, started, other):
    a_claim(started)
    sign_in(client, started).post(PAGE, {"action": "request", "confirm": "on", "withdraw": "on"})
    assert DeletionRequest.objects.get(user=started).withdraw_claims is True
    other_client = sign_in(Client(), other)
    other_client.post(PAGE, {"action": "request", "confirm": "on", "withdraw": "on"})
    assert DeletionRequest.objects.get(user=other).withdraw_claims is False


def test_cancel_removes_the_request_and_nothing_else(client, started):
    task = Task.objects.create(title="T")
    TaskClaim.objects.create(user=started, task=task)
    sign_in(client, started)
    client.post(PAGE, {"action": "request", "confirm": "on"})
    got = client.post(PAGE, {"action": "cancel"}, follow=True)
    assert not DeletionRequest.objects.exists() and TaskClaim.objects.count() == 1
    assert "Your request was cancelled" in got.content.decode()
    assert client.post(PAGE, {"action": "cancel"}).status_code == 302  # again: nothing to do, no failure


def test_a_person_cannot_act_on_another_person(client, started, other):
    DeletionRequest.objects.create(user=other)
    sign_in(client, started)
    client.post(PAGE, {"action": "cancel", "user": other.pk, "user_id": other.pk})
    client.post(PAGE, {"action": "request", "confirm": "on", "user": other.pk})
    assert DeletionRequest.objects.filter(user=other).exists()
    assert DeletionRequest.objects.filter(user=started).exists()


def test_an_unknown_action_and_a_wrong_method_are_refused(client, started):
    sign_in(client, started)
    assert client.post(PAGE, {"action": "nope"}).status_code == 400
    assert client.put(PAGE).status_code == 405


def test_a_form_without_the_csrf_token_is_refused(started):
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(started)
    assert strict.post(PAGE, {"action": "request", "confirm": "on"}).status_code == 403
    assert not DeletionRequest.objects.exists()


def test_the_list_holds_the_join_date_the_last_sign_in_and_the_sign_in_id(client, started):
    from datetime import datetime, timezone

    from dashboard.models import Identity
    Identity.objects.create(user=started, issuer="https://lt.example", sub="did:lt:abc")
    client.force_login(started)   # a sign-in sets last_login, so it is set after
    type(started).objects.filter(pk=started.pk).update(
        date_joined=datetime(2026, 3, 4, tzinfo=timezone.utc), last_login=datetime(2026, 5, 6, 7, 8, tzinfo=timezone.utc))
    html = client.get(PAGE).content.decode()
    assert "Joined" in html and "4 March 2026" in html
    assert "Last signed in" in html and "6 May 2026, 07:08 UTC" in html
    assert "Your LinkedTrust sign-in ID" in html and "did:lt:abc" in html


def test_no_identity_and_no_sign_in_read_well(client, started):
    client.force_login(started)
    type(started).objects.filter(pk=started.pk).update(last_login=None)
    html = client.get(PAGE).content.decode()
    assert "not recorded" in html and "<dd>none</dd>" in html


def test_another_persons_sign_in_id_is_not_shown(client, started, other):
    from dashboard.models import Identity
    Identity.objects.create(user=other, issuer="https://lt.example", sub="did:lt:theirs")
    assert "did:lt:theirs" not in sign_in(client, started).get(PAGE).content.decode()


@pytest.mark.django_db
def test_the_first_dates_are_shown_and_an_estimate_is_marked(client, person):
    from dashboard.models import VolunteerMilestone
    VolunteerMilestone.objects.create(user=person, first_signed_in_at="2026-02-03T10:00:00Z",
                                      first_sign_in_estimated=True, first_claimed_at="2026-03-04T10:00:00Z")
    html = sign_in(client, person).get(PAGE).content.decode()
    assert "3 February 2026 (an estimate: the day your account was made)" in html
    assert "4 March 2026" in html


@pytest.mark.django_db
def test_without_a_record_the_first_dates_say_not_recorded(client, person):
    html = sign_in(client, person).get(PAGE).content.decode()
    assert html.count("not recorded") >= 2


@pytest.mark.django_db
def test_the_page_says_what_the_team_s_editors_can_see(client, person):
    html = sign_in(client, person).get(PAGE).content.decode()
    assert ("The team’s editors can see your name, email, sign-in dates, first task date and whether "
            "you finished a task, so they can follow up with you.") in html


@pytest.mark.django_db
def test_the_page_says_where_other_volunteers_see_the_name(client, person, other):
    """And it is true: the name on a one-person task, and nowhere the email."""
    person.first_name = "Ana Diaz"
    person.save()
    TaskClaim.objects.create(user=person, task=Task.objects.create(title="Call", capacity=1),
                             completed_at="2026-01-02T00:00:00Z", points=1)
    html = sign_in(client, person).get(PAGE).content.decode()
    assert "Other volunteers see your name, never your email, on a task or board item for one person" in html
    seen = sign_in(client, other).get("/api/tasks/").content.decode()
    assert "Ana Diaz" in seen and person.email not in seen
