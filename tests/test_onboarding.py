"""VolKit's own onboarding list: the steps, the person's ticks, and the certificate
that depends on them. Only the person changes their own."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from dashboard.models import OnboardingState

EMBED = {"HTTP_X_EMBED": "1", "HTTP_ORIGIN": "https://cards.example"}
URL = "/api/me/onboarding/"


@pytest.fixture
def person(db):
    return get_user_model().objects.create_user(username="a@example.com", email="a@example.com")


@pytest.fixture
def other(db):
    return get_user_model().objects.create_user(username="s@example.com", email="s@example.com")


def tick(client, step, done=True):
    return client.post(URL, {"step": step, "done": done}, content_type="application/json", **EMBED)


def test_the_list_is_the_file(client, person):
    client.force_login(person)
    got = client.get(URL).json()
    assert got["steps"], "the list is empty"
    assert all(s["id"] and s["label"] for s in got["steps"])
    assert got["done"] == 0
    assert got["total"] == len(got["steps"])
    assert got["certificate"] == {"ready": False, "remaining": got["total"]}
    assert got["guide_url"].startswith("https://")


def test_a_ticked_step_is_kept(client, person):
    client.force_login(person)
    step = client.get(URL).json()["steps"][0]["id"]
    assert tick(client, step).status_code == 200
    got = client.get(URL).json()
    assert got["steps"][0]["done"] is True
    assert got["done"] == 1
    assert got["certificate"]["remaining"] == got["total"] - 1
    assert OnboardingState.objects.get(user=person).done == [step]


def test_a_step_can_be_unticked(client, person):
    client.force_login(person)
    step = client.get(URL).json()["steps"][0]["id"]
    tick(client, step)
    tick(client, step, done=False)
    assert client.get(URL).json()["done"] == 0


def test_the_certificate_is_ready_when_the_list_is(client, person):
    client.force_login(person)
    for step in client.get(URL).json()["steps"]:
        tick(client, step["id"])
    got = client.get(URL).json()
    assert got["done"] == got["total"]
    assert got["certificate"] == {"ready": True, "remaining": 0}


def test_one_person_s_progress_is_not_another_s(client, person, other):
    client.force_login(person)
    step = client.get(URL).json()["steps"][0]["id"]
    tick(client, step)
    client.force_login(other)
    assert client.get(URL).json()["done"] == 0
    assert OnboardingState.objects.filter(user=other).count() == 0


def test_an_unknown_step_is_refused(client, person):
    client.force_login(person)
    assert tick(client, "not-a-step").status_code == 400
    assert client.post(URL, {"step": "x"}, content_type="application/json", **EMBED).status_code == 400
    assert client.post(URL, {"done": True}, content_type="application/json", **EMBED).status_code == 400


def test_signed_out_is_told_to_sign_in(client, db):
    assert client.get(URL).status_code == 401


def test_a_write_from_an_unlisted_origin_is_refused(client, person):
    c = Client(enforce_csrf_checks=True)
    c.force_login(person)
    r = c.post(URL, {"step": "x", "done": True}, content_type="application/json",
               HTTP_X_EMBED="1", HTTP_ORIGIN="https://elsewhere.example")
    assert r.status_code == 403


def test_the_card_is_on_the_home_dashboard(client, person):
    client.force_login(person)
    body = client.get("/").content.decode()
    assert 'data-card="getting-started"' in body
    assert "<volkit-getting-started" in body
