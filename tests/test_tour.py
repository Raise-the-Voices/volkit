"""The guided tour: whether the person has seen it. Opens once, then only on request."""

import pytest
from rest_framework.test import APIClient

from conftest import EMBED

from dashboard.models import OnboardingState

URL = "/api/me/tour/"


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def test_a_new_person_has_not_seen_it(person):
    assert client_for(person).get(URL).json() == {"seen": False}


def test_seeing_it_is_kept(person):
    client = client_for(person)
    assert client.post(URL).json() == {"seen": True}
    assert client.get(URL).json() == {"seen": True}


def test_the_first_time_is_kept(person):
    client = client_for(person)
    client.post(URL)
    first = OnboardingState.objects.get(user=person).tour_seen_at
    client.post(URL)
    assert OnboardingState.objects.get(user=person).tour_seen_at == first


def test_it_is_each_person_own(person, other):
    client_for(person).post(URL)
    assert client_for(other).get(URL).json() == {"seen": False}


def test_it_does_not_touch_the_onboarding_ticks(started):
    before = OnboardingState.objects.get(user=started)
    client_for(started).post(URL)
    after = OnboardingState.objects.get(user=started)
    assert after.done == before.done and after.completed_at == before.completed_at


@pytest.mark.parametrize("method", ["get", "post"])
def test_it_needs_a_sign_in(db, method):
    assert getattr(APIClient(), method)(URL).status_code in (401, 403)


def test_seeing_the_tour_does_not_redate_the_ticked_steps(client, person):
    row = OnboardingState.objects.create(user=person, done=["a"])
    client.force_login(person)
    assert client.post("/api/me/tour/", **EMBED).status_code == 200
    ticked = row.updated_at
    row.refresh_from_db()
    assert row.tour_seen_at and row.updated_at == ticked
