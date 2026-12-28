"""The first sign-in and the first claim are written once and never change."""

from datetime import timedelta
from unittest import mock

from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory, override_settings
from django.utils import timezone

from conftest import EMBED
from dashboard import milestones
from dashboard.auth import Callback
from dashboard.expiry import release_expired
from dashboard.models import BoardClaim, Task, TaskClaim, VolunteerMilestone
from test_board_claims import ON, Board, board, claim as take_board_item, listed  # noqa: F401


def got(user):
    return VolunteerMilestone.objects.get(user=user)


def sign_in(sub, email="new@example.com"):
    callback = Callback()
    callback.get_or_create_user({"sub": sub, "email": email, "email_verified": True})
    request = RequestFactory().get("/auth/callback/")
    SessionMiddleware(lambda r: None).process_request(request)
    callback._success(request, {})
    return callback._person


def test_a_self_registered_person_has_their_first_sign_in_recorded(db):
    before = timezone.now()
    user = sign_in("1")
    row = got(user)
    assert before <= row.first_signed_in_at <= timezone.now()
    assert row.first_sign_in_estimated is False and row.first_claimed_at is None


def test_an_invited_person_records_the_sign_in_not_the_invite(db):
    from dashboard.people import ensure_account
    from django.contrib.auth import get_user_model
    ensure_account("new@example.com")
    invited = get_user_model().objects.get(email="new@example.com")
    get_user_model().objects.filter(pk=invited.pk).update(date_joined=timezone.now() - timedelta(days=40))
    assert not VolunteerMilestone.objects.filter(user=invited).exists()
    user = sign_in("2")
    assert user == invited
    assert got(user).first_signed_in_at > timezone.now() - timedelta(minutes=1)


def test_a_second_sign_in_changes_nothing(db):
    user = sign_in("3")
    first = got(user).first_signed_in_at
    sign_in("3")
    assert got(user).first_signed_in_at == first
    assert VolunteerMilestone.objects.count() == 1


def test_an_estimate_is_replaced_by_nothing_once_a_date_is_there(person):
    """A backfilled estimate stays: a date that is set never changes."""
    when = timezone.now() - timedelta(days=90)
    VolunteerMilestone.objects.create(user=person, first_signed_in_at=when, first_sign_in_estimated=True)
    milestones.signed_in(person)
    row = VolunteerMilestone.objects.get(user=person)
    assert row.first_signed_in_at == when and row.first_sign_in_estimated is True


def test_a_person_with_a_claim_and_no_sign_in_date_gets_one_when_they_sign_in(person):
    milestones.claimed(person)
    milestones.signed_in(person)
    row = VolunteerMilestone.objects.get(user=person)
    assert row.first_signed_in_at and row.first_claimed_at


# --- The first claim. ---------------------------------------------------------

def a_task(**over):
    return Task.objects.create(title="Call", description="Call them", **over)


def test_a_first_local_claim_is_recorded_once(client, person):
    client.force_login(person)
    one, two = a_task(), a_task()
    assert client.post(f"/api/tasks/{one.pk}/claim/", **EMBED).status_code in (200, 201)
    first = VolunteerMilestone.objects.get(user=person).first_claimed_at
    assert first is not None
    client.post(f"/api/tasks/{two.pk}/claim/", **EMBED)
    assert VolunteerMilestone.objects.get(user=person).first_claimed_at == first


def test_the_first_claim_stays_after_release(client, person):
    client.force_login(person)
    task = a_task()
    client.post(f"/api/tasks/{task.pk}/claim/", **EMBED)
    client.delete(f"/api/tasks/{task.pk}/claim/", **EMBED)
    assert not TaskClaim.objects.exists()
    assert VolunteerMilestone.objects.get(user=person).first_claimed_at is not None


def test_the_first_claim_stays_after_expiry(person):
    task = a_task()
    claim = TaskClaim.objects.create(user=person, task=task)
    milestones.claimed(person)
    TaskClaim.objects.filter(pk=claim.pk).update(created_at=timezone.now() - timedelta(days=30))
    release_expired()
    assert not TaskClaim.objects.exists()
    assert VolunteerMilestone.objects.get(user=person).first_claimed_at is not None


def test_a_refused_local_claim_records_nothing(client, person, other):
    task = a_task()
    TaskClaim.objects.create(user=other, task=task)
    client.force_login(person)
    assert client.post(f"/api/tasks/{task.pk}/claim/", **EMBED).status_code == 409
    assert not VolunteerMilestone.objects.filter(user=person, first_claimed_at__isnull=False).exists()


def test_a_first_board_claim_is_recorded(client, person, board):  # noqa: F811
    client.force_login(person)
    assert take_board_item(client).status_code == 201
    assert VolunteerMilestone.objects.get(user=person).first_claimed_at is not None


def test_a_refused_board_claim_records_nothing(client, person):
    client.force_login(person)
    with override_settings(**ON), mock.patch("urllib.request.urlopen", Board([], by_ref=None)):
        assert take_board_item(client).status_code == 404
    assert not VolunteerMilestone.objects.filter(user=person).exists()
    assert not BoardClaim.objects.exists()
