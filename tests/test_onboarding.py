"""VolKit's own onboarding list: the steps, the person's ticks, and the certificate
that depends on them. Only the person changes their own."""

import json

from django.test import Client

from conftest import EMBED
from dashboard import onboarding
from dashboard.models import OnboardingState

URL = "/api/me/onboarding/"


def tick(client, step, done=True):
    return client.post(URL, {"step": step, "done": done}, content_type="application/json", **EMBED)


def test_the_list_is_the_file(client, person):
    client.force_login(person)
    got = client.get(URL).json()
    assert got["steps"], "the list is empty"
    assert all(s["id"] and s["label"] for s in got["steps"])
    assert got["done"] == 0
    assert got["total"] == len(got["steps"])
    assert got["certificate"]["ready"] is False
    assert got["certificate"]["remaining"] == got["total"]
    assert got["guide_url"].startswith("https://")


def test_the_certificate_carries_its_words(client, person):
    """The card prints the words the server sends, so the two cards that say
    the certificate's state say the same thing."""
    client.force_login(person)
    got = client.get(URL).json()
    assert got["certificate"]["words"]
    assert "steps remain" in got["certificate"]["words"]


def test_the_words_change_when_the_list_is_finished(client, person):
    client.force_login(person)
    for step in client.get(URL).json()["steps"]:
        tick(client, step["id"])
    words = client.get(URL).json()["certificate"]["words"]
    assert words == "All steps are done. Well done!"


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
    assert got["certificate"]["ready"] is True
    assert got["certificate"]["remaining"] == 0


def test_the_moment_the_list_is_finished_is_written_down(client, person):
    """When the last step is ticked, the time it happened is kept."""
    client.force_login(person)
    steps = client.get(URL).json()["steps"]
    for step in steps[:-1]:
        tick(client, step["id"])
    assert OnboardingState.objects.get(user=person).completed_at is None
    tick(client, steps[-1]["id"])
    assert OnboardingState.objects.get(user=person).completed_at is not None


def test_a_step_the_list_no_longer_has_does_not_stop_the_finish(client, person):
    OnboardingState.objects.create(user=person, done=["a-step-of-before"])
    client.force_login(person)
    for step in client.get(URL).json()["steps"]:
        tick(client, step["id"])
    assert OnboardingState.objects.get(user=person).completed_at is not None


def test_a_later_tick_does_not_move_the_moment(client, person):
    """The time the list was finished does not change because the person
    ticked something again."""
    client.force_login(person)
    steps = client.get(URL).json()["steps"]
    for step in steps:
        tick(client, step["id"])
    first = OnboardingState.objects.get(user=person).completed_at
    tick(client, steps[0]["id"], done=False)
    tick(client, steps[0]["id"])
    assert OnboardingState.objects.get(user=person).completed_at == first


def test_an_untick_does_not_take_the_moment_away(client, person):
    """The person did finish the list, and that happened when it happened."""
    client.force_login(person)
    steps = client.get(URL).json()["steps"]
    for step in steps:
        tick(client, step["id"])
    first = OnboardingState.objects.get(user=person).completed_at
    tick(client, steps[0]["id"], done=False)
    assert OnboardingState.objects.get(user=person).completed_at == first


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


def test_the_card_is_on_the_home_dashboard(client, started):
    client.force_login(started)
    body = client.get("/").content.decode()
    assert 'data-card="getting-started"' in body
    assert "<volkit-getting-started" in body


# --- the page the steps are worked through on -------------------------------

def test_a_volunteer_who_has_not_finished_lands_on_the_steps(client, person):
    """The list is not finished, so the volunteer comes to it first."""
    client.force_login(person)
    got = client.get("/")
    assert got.status_code == 302
    assert got["Location"] == "/onboarding/"


def test_a_volunteer_who_has_finished_lands_on_the_dashboard(client, started):
    """The list is finished, so the volunteer goes where the work is."""
    client.force_login(started)
    assert client.get("/").status_code == 200


def test_the_steps_have_a_page_of_their_own(client, person):
    client.force_login(person)
    body = client.get("/onboarding/").content.decode()
    assert "<volkit-getting-started" in body
    assert 'data-mode="checklist"' in body


def test_the_page_counts_the_steps_the_list_has(client, person, tmp_path, monkeypatch):
    """A step added to the file changes the words on the page, and nothing else."""
    listed = tmp_path / "onboarding.json"
    listed.write_text(json.dumps({"steps": [{"id": f"s{n}", "label": f"Step {n}"} for n in range(5)]}))
    monkeypatch.setattr(onboarding, "LIST_FILE", listed)
    client.force_login(person)
    body = client.get("/onboarding/").content.decode()
    assert "5 steps to get you started." in body
    assert "Your steps" in body


def test_the_page_says_that_the_dashboard_follows(client, person, started):
    """Only while the list is not finished: afterwards the dashboard is already open."""
    client.force_login(person)
    total = len(client.get(URL).json()["steps"])
    assert f"Tick all {total} and your dashboard opens." in client.get("/onboarding/").content.decode()
    client.force_login(started)
    assert "your dashboard opens" not in client.get("/onboarding/").content.decode()


def test_the_page_does_not_send_the_volunteer_away(client, started):
    """Whoever comes to the page stays, whether the list is finished or not."""
    client.force_login(started)
    got = client.get("/onboarding/")
    assert got.status_code == 200
    assert "Getting started" in got.content.decode()


def test_the_page_needs_a_sign_in(client, db):
    got = client.get("/onboarding/")
    assert got.status_code == 302
    assert "/auth/login/" in got["Location"]


def test_the_other_dashboards_are_not_gated(client, person):
    """Only `/` decides where a volunteer goes. The other pages are open."""
    client.force_login(person)
    assert client.get("/d/activity/").status_code == 200


def test_the_dashboard_holds_the_steps_as_a_reference(client, started):
    """The card on the dashboard is a reference: the steps, to be read."""
    client.force_login(started)
    body = client.get("/").content.decode()
    assert 'data-mode="reference"' in body
