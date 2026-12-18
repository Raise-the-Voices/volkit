"""Which tasks count toward which certificate, and how many it takes."""

import pytest
from django.utils import timezone

from dashboard.certificates import certificate_progress
from dashboard.models import Certificate, Task, TaskClaim

from conftest import EMBED

TASKS = "/api/tasks/"
MINE = "/api/me/certificates/"


def a_certificate(slug="advocate", required=3, **over):
    return Certificate.objects.create(name=slug.title(), slug=slug, tasks_required=required, **over)


def finish(person, certificate, how_many=1):
    for n in range(how_many):
        task = Task.objects.create(title=f"Task {n}", description="It is short.", certificate=certificate)
        TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now())


def row(client, slug):
    return next(r for r in client.get(MINE).json()["certificates"] if r["id"] == slug)


def test_the_number_of_tasks_is_the_admin_s_to_change(client, person):
    """The same volunteer, the same two tasks: ready or not by the number."""
    certificate = a_certificate(required=3)
    finish(person, certificate, 2)
    client.force_login(person)
    assert row(client, "advocate")["state"] == "in_progress"
    certificate.tasks_required = 2
    certificate.save()
    got = row(client, "advocate")
    assert (got["state"], got["progress"], got["target"]) == ("ready", 2, 2)


def test_progress_stops_at_the_number_it_takes(client, person):
    certificate = a_certificate(required=2)
    finish(person, certificate, 4)
    assert certificate_progress(person, certificate) == {"done": 2, "target": 2}


def test_a_task_with_no_certificate_counts_toward_none(client, person):
    certificate = a_certificate(required=1)
    finish(person, None)
    client.force_login(person)
    assert client.get(MINE).json()["certificates"] == []
    assert certificate_progress(person, certificate)["done"] == 0


def test_a_task_of_another_certificate_does_not_count(client, person):
    one, two = a_certificate("one", 1), a_certificate("two", 1)
    finish(person, two)
    client.force_login(person)
    assert row(client, "one")["progress"] == 0
    assert row(client, "two")["state"] == "ready"
    assert certificate_progress(person, one)["done"] == 0


def test_a_task_that_was_taken_but_not_finished_does_not_count(client, person):
    certificate = a_certificate(required=1)
    task = Task.objects.create(title="t", description="d", certificate=certificate)
    TaskClaim.objects.create(user=person, task=task)
    assert certificate_progress(person, certificate)["done"] == 0


def test_a_certificate_that_is_not_offered_is_not_a_row(client, person):
    finish(person, a_certificate(required=1, active=False))
    client.force_login(person)
    assert client.get(MINE).json()["certificates"] == []


def test_one_person_s_tasks_are_not_another_s(client, person, other):
    certificate = a_certificate(required=1)
    finish(other, certificate)
    client.force_login(person)
    assert client.get(MINE).json()["certificates"] == []


def test_the_editor_chooses_the_certificate_of_a_task(client, editor):
    certificate = a_certificate("advocate")
    client.force_login(editor)
    made = client.post(TASKS, {"title": "t", "description": "d", "certificate": "advocate"},
                       content_type="application/json", **EMBED)
    assert made.status_code == 201
    assert made.json()["certificate"] == "advocate"
    assert made.json()["certificate_name"] == certificate.name
    assert Task.objects.get().certificate == certificate


def test_a_task_can_count_toward_none(client, editor):
    client.force_login(editor)
    made = client.post(TASKS, {"title": "t", "description": "d", "certificate": None},
                       content_type="application/json", **EMBED)
    assert made.status_code == 201
    assert Task.objects.get().certificate is None


def test_an_unknown_certificate_is_refused(client, editor):
    client.force_login(editor)
    made = client.post(TASKS, {"title": "t", "description": "d", "certificate": "nope"},
                       content_type="application/json", **EMBED)
    assert made.status_code == 400
    assert not Task.objects.exists()


def test_a_deleted_certificate_leaves_its_tasks_counting_toward_none(person):
    certificate = a_certificate()
    finish(person, certificate)
    certificate.delete()
    assert Task.objects.get().certificate is None


def test_the_editor_is_told_what_a_task_can_count_toward(client, editor, person):
    a_certificate("advocate")
    a_certificate("hidden", active=False)
    client.force_login(editor)
    assert client.get(TASKS).json()["certificates"] == [
        {"slug": "case-advocate", "name": "Case Advocate"}, {"slug": "advocate", "name": "Advocate"}]
    client.force_login(person)
    assert client.get(TASKS).json()["certificates"] == []


def test_the_task_s_page_names_its_own_certificate(client, person):
    certificate = a_certificate("advocate", 4)
    task = Task.objects.create(title="t", description="d", certificate=certificate)
    client.force_login(person)
    assert "Counts toward your Advocate certificate — 0 of 4 done" in client.get(f"/tasks/{task.id}/").content.decode()


# --- Asking for a certificate ---------------------------------------------------

from dashboard.models import CertificateRequest  # noqa: E402


def ask(client, slug="advocate"):
    return client.post(f"/api/me/certificates/{slug}/request/", {}, content_type="application/json", **EMBED)


def test_a_person_who_finished_the_tasks_can_ask(client, person):
    certificate = a_certificate(required=2)
    finish(person, certificate, 2)
    client.force_login(person)
    made = ask(client)
    assert made.status_code == 201
    assert made.json()["state"] == "requested"
    assert row(client, "advocate")["state"] == "requested"
    request = CertificateRequest.objects.get()
    assert (request.user, request.certificate, request.issued_at, request.link) == (person, certificate, None, "")


def test_the_server_refuses_an_ask_below_the_number(client, person):
    a_certificate(required=3)
    finish(person, Certificate.objects.get(slug="advocate"), 2)
    client.force_login(person)
    assert ask(client).status_code == 409
    assert not CertificateRequest.objects.exists()


def test_a_second_ask_is_refused(client, person):
    finish(person, a_certificate(required=1))
    client.force_login(person)
    assert ask(client).status_code == 201
    assert ask(client).status_code == 409
    assert CertificateRequest.objects.count() == 1


def test_an_issued_certificate_cannot_be_asked_for_again(client, person, editor):
    certificate = a_certificate(required=1)
    finish(person, certificate)
    CertificateRequest.objects.create(user=person, certificate=certificate, issued_at=timezone.now(),
                                      issued_by=editor, link="https://certs.example/1")
    client.force_login(person)
    assert ask(client).status_code == 409
    assert CertificateRequest.objects.count() == 1


def test_a_press_that_loses_the_race_creates_no_second_row(client, person, monkeypatch):
    """Two presses at once: both pass the checks, the unique constraint lets one in."""
    certificate = a_certificate(required=1)
    finish(person, certificate)
    client.force_login(person)
    real = CertificateRequest.objects.filter

    class Blind:
        def exists(self):
            return False

    monkeypatch.setattr(CertificateRequest.objects, "filter",
                        lambda *a, **k: Blind() if k.get("certificate") else real(*a, **k))
    CertificateRequest.objects.create(user=person, certificate=certificate)
    assert ask(client).status_code == 409
    assert CertificateRequest.objects.count() == 1


def test_an_unknown_or_unoffered_certificate_is_not_found(client, person):
    finish(person, a_certificate("off", 1, active=False))
    client.force_login(person)
    assert ask(client, "nope").status_code == 404
    assert ask(client, "off").status_code == 404


def test_asking_needs_a_sign_in(client, db):
    a_certificate()
    assert ask(client).status_code == 401


def test_an_ask_is_always_the_signed_in_person_s(client, person, other):
    certificate = a_certificate(required=1)
    finish(other, certificate)
    client.force_login(person)
    assert ask(client).status_code == 409
    assert not CertificateRequest.objects.exists()


def test_a_person_sees_only_their_own_ask(client, person, other):
    certificate = a_certificate(required=1)
    finish(person, certificate)
    finish(other, certificate)
    client.force_login(other)
    ask(client)
    client.force_login(person)
    assert row(client, "advocate")["state"] == "ready"


def test_the_card_stays_when_the_only_progress_is_an_ask(client, person):
    """Tasks gone after the ask: the ask is still something to show."""
    certificate = a_certificate(required=1)
    CertificateRequest.objects.create(user=person, certificate=certificate)
    client.force_login(person)
    assert row(client, "advocate")["state"] == "requested"
