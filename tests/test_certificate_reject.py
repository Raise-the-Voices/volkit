"""The staff may turn a certificate request down; the person may ask again."""

import pytest

from conftest import EMBED
from dashboard.certificates import open_requests
from dashboard.models import Certificate, CertificateRequest, Task, TaskClaim
from django.utils import timezone

JSON = {"content_type": "application/json", **EMBED}


@pytest.fixture
def ask(person):
    certificate = Certificate.objects.create(name="One", slug="one", tasks_required=1)
    task = Task.objects.create(title="t", description="d", certificate=certificate)
    TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now(), points=1)
    return CertificateRequest.objects.create(user=person, certificate=certificate)


def reject(client, ask, reason="Not done yet."):
    return client.post(f"/api/certificates/requests/{ask.pk}/reject/", {"reason": reason}, **JSON)


def row(client):
    return next(r for r in client.get("/api/me/certificates/").json()["certificates"] if r["id"] == "one")


def test_a_rejected_request_says_why_and_can_be_asked_again(client, person, editor, ask):
    client.force_login(editor)
    assert reject(client, ask, "The call was not made.").status_code == 200
    assert open_requests() == 0
    assert "The call was not made." in client.get("/certificates/requests/").content.decode()
    client.force_login(person)
    got = row(client)
    assert got["state"] == "ready"
    assert got["rejected"] == {"reason": "The call was not made."}
    assert client.post("/api/me/certificates/one/request/", {}, **JSON).status_code == 201
    assert row(client)["state"] == "requested"
    assert open_requests() == 1


def test_only_staff_reject(client, person, ask):
    client.force_login(person)
    assert reject(client, ask).status_code == 403
    assert open_requests() == 1


def test_a_rejected_request_is_not_issued(client, editor, ask):
    client.force_login(editor)
    reject(client, ask)
    got = client.post(f"/api/certificates/requests/{ask.pk}/issue/", {"link": "https://x.org/c"}, **JSON)
    assert got.status_code == 409


def test_an_issued_one_is_not_rejected(client, editor, ask):
    client.force_login(editor)
    client.post(f"/api/certificates/requests/{ask.pk}/issue/", {"link": "https://x.org/c"}, **JSON)
    assert reject(client, ask).status_code == 409


def test_a_reason_is_required(client, editor, ask):
    client.force_login(editor)
    assert reject(client, ask, "  ").status_code == 400
    assert open_requests() == 1


def test_reject_ask_again_reject_again_then_issue(client, person, editor, ask):
    def ask_again():
        client.force_login(person)
        assert client.post("/api/me/certificates/one/request/", {}, **JSON).status_code == 201
        client.force_login(editor)

    client.force_login(editor)
    reject(client, ask, "First reason.")
    ask_again()
    assert reject(client, ask, "Second reason.").status_code == 200
    client.force_login(person)
    assert row(client)["rejected"] == {"reason": "Second reason."}
    ask_again()
    got = client.post(f"/api/certificates/requests/{ask.pk}/issue/", {"link": "https://x.org/c"}, **JSON)
    assert got.status_code == 200
    client.force_login(person)
    assert row(client)["link"] == "https://x.org/c"
    assert CertificateRequest.objects.count() == 1
