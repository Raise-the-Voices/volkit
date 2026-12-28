"""Issuing a certificate request with LinkedTrust set up: an empty link publishes one claim
and its public page becomes the link; a given link is the manual path, as before. With
LinkedTrust off nothing changes. Nothing here reaches a network."""

import logging

import pytest
from django.utils import timezone

from conftest import EMBED
from dashboard import certificates, linkedtrust
from dashboard.models import Certificate, CertificateRequest, Identity, Task, TaskClaim

from linkedtrust_fake import BASE, CLIENT_ID, CLIENT_SECRET, Answer, FakeLinkedTrust

ISSUE = "/api/certificates/requests/{}/issue/"
MINE = "/api/me/certificates/"


@pytest.fixture
def lt(settings, monkeypatch):
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = CLIENT_ID
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = CLIENT_SECRET
    settings.VOLKIT_LINKEDTRUST_URL = BASE
    settings.OIDC_ISSUER = BASE
    settings.SITE_NAME = "Raise the Voices"
    fake = FakeLinkedTrust()
    monkeypatch.setattr(linkedtrust, "_opener", fake)
    return fake


@pytest.fixture
def off_net(monkeypatch):
    """With LinkedTrust off, any request to it is a failure."""
    fake = FakeLinkedTrust()
    monkeypatch.setattr(linkedtrust, "_opener", fake)
    return fake


@pytest.fixture
def signed_in(person):
    Identity.objects.create(user=person, issuer=BASE, sub="42")
    return person


def an_ask(person, level="silver"):
    certificate = Certificate.objects.create(name="Storyteller", slug="storyteller",
                                             silver_points=5, gold_points=12, platinum_points=30)
    return CertificateRequest.objects.create(user=person, certificate=certificate, level=level)


def issue(client, asked, **body):
    return client.post(ISSUE.format(asked.id), body, content_type="application/json", **EMBED)


# --- Off: as it always was ------------------------------------------------------

def test_off_an_empty_link_is_still_refused_and_nothing_is_sent(client, signed_in, editor, off_net):
    asked = an_ask(signed_in)
    client.force_login(editor)
    for body in ({}, {"link": ""}, {"link": "   "}):
        got = issue(client, asked, **body)
        assert got.status_code == 400 and "link" in got.json()
    assert off_net.seen == []
    asked.refresh_from_db()
    assert asked.issued_at is None


def test_off_a_link_issues_as_before(client, signed_in, editor, off_net):
    asked = an_ask(signed_in)
    client.force_login(editor)
    got = issue(client, asked, link="https://certs.example/abc")
    assert got.status_code == 200
    assert got.json()["link"] == "https://certs.example/abc"
    assert got.json()["linkedtrust"] is False
    asked.refresh_from_db()
    assert (asked.issued_by, asked.linkedtrust_claim_id) == (editor, "")
    assert off_net.seen == []


def test_the_list_says_it_is_off(client, signed_in, off_net):
    client.force_login(signed_in)
    assert client.get(MINE, **EMBED).json()["linkedtrust"] is False


# --- On: an empty link publishes ------------------------------------------------

def test_on_an_empty_link_publishes_and_stores_the_public_page(client, signed_in, editor, lt):
    asked = an_ask(signed_in)
    client.force_login(editor)
    got = issue(client, asked, link="")
    assert got.status_code == 200
    assert got.json()["link"] == f"{BASE}/api/share/4242"
    assert got.json()["linkedtrust"] is True
    asked.refresh_from_db()
    assert (asked.link, asked.linkedtrust_claim_id, asked.issued_by) == (f"{BASE}/api/share/4242", "4242", editor)
    assert asked.issued_at is not None
    assert lt.seen[0][3]["subject"] == f"{BASE}/user/42"
    assert lt.seen[0][3]["object"] == "Raise the Voices volunteer: Silver level"


@pytest.mark.parametrize("body", [{}, {"link": None}, {"link": "  "}])
def test_on_a_missing_or_blank_link_publishes(client, signed_in, editor, lt, body):
    asked = an_ask(signed_in)
    client.force_login(editor)
    assert issue(client, asked, **body).status_code == 200
    assert lt.methods() == ["POST", "GET"]


def test_the_source_is_this_apps_own_address(client, signed_in, editor, lt, settings):
    settings.VOLKIT_PUBLIC_URL = "https://dash.example"
    asked = an_ask(signed_in)
    client.force_login(editor)
    issue(client, asked)
    assert lt.seen[0][3]["sourceURI"] == "https://dash.example"


def test_the_source_without_a_public_url_is_the_requests_origin(client, signed_in, editor, lt, settings):
    settings.VOLKIT_PUBLIC_URL = ""
    asked = an_ask(signed_in)
    client.force_login(editor)
    issue(client, asked)
    assert lt.seen[0][3]["sourceURI"] == "http://testserver"


def test_the_volunteer_sees_the_public_page_as_the_certificate(client, signed_in, editor, lt):
    asked = an_ask(signed_in)
    task = Task.objects.create(title="T", description="Short.", points=5)
    TaskClaim.objects.create(user=signed_in, task=task, completed_at=timezone.now(), points=5)
    client.force_login(editor)
    issue(client, asked)
    client.force_login(signed_in)
    row = next(r for r in client.get(MINE, **EMBED).json()["certificates"] if r["id"] == "storyteller")
    assert row["state"] == "issued"
    assert row["link"] == f"{BASE}/api/share/4242"


def test_the_list_says_it_is_on(client, signed_in, lt):
    client.force_login(signed_in)
    assert client.get(MINE, **EMBED).json()["linkedtrust"] is True


def test_a_certificate_without_levels_is_published_by_its_name(client, signed_in, editor, lt):
    certificate = Certificate.objects.create(name="Case Advocate", slug="advocate")
    asked = CertificateRequest.objects.create(user=signed_in, certificate=certificate)
    client.force_login(editor)
    assert issue(client, asked).status_code == 200
    assert lt.seen[0][3]["object"] == "Raise the Voices volunteer: Case Advocate"


# --- On: a given link is the manual path ----------------------------------------

def test_on_a_given_link_is_kept_and_nothing_is_published(client, signed_in, editor, lt):
    asked = an_ask(signed_in)
    client.force_login(editor)
    got = issue(client, asked, link="https://certs.example/abc")
    assert got.status_code == 200
    assert got.json() == {"id": asked.id, "issued_at": got.json()["issued_at"],
                          "link": "https://certs.example/abc", "linkedtrust": False}
    asked.refresh_from_db()
    assert (asked.link, asked.linkedtrust_claim_id) == ("https://certs.example/abc", "")
    assert lt.seen == []


def test_on_a_bad_link_is_still_refused_and_nothing_is_published(client, signed_in, editor, lt):
    asked = an_ask(signed_in)
    client.force_login(editor)
    assert issue(client, asked, link="javascript:alert(1)").status_code == 400
    assert lt.seen == []


# --- On: when LinkedTrust or the person is the problem --------------------------

def test_a_person_with_no_sign_in_is_refused_clearly_and_nothing_is_issued(client, person, editor, lt):
    asked = an_ask(person)
    client.force_login(editor)
    got = issue(client, asked)
    assert got.status_code == 502
    assert "not signed in with LinkedTrust" in got.json()["detail"]
    assert lt.seen == []
    asked.refresh_from_db()
    assert (asked.issued_at, asked.link, asked.linkedtrust_claim_id) == (None, "", "")


def test_an_id_that_is_not_a_number_is_refused_clearly(client, person, editor, lt):
    Identity.objects.create(user=person, issuer=BASE, sub="not-a-number")
    asked = an_ask(person)
    client.force_login(editor)
    got = issue(client, asked)
    assert got.status_code == 502 and "can publish" in got.json()["detail"]
    assert lt.seen == []


@pytest.mark.parametrize("create", [Answer(500, {}), Answer(401, {}), Answer(201, b"not json"),
                                    Answer(201, {}), Answer(409, {"code": "X"})])
def test_a_failure_at_linkedtrust_issues_nothing(client, signed_in, editor, lt, create):
    lt.create = create
    asked = an_ask(signed_in)
    client.force_login(editor)
    got = issue(client, asked)
    assert got.status_code == 502
    assert len(got.json()["detail"]) <= 200
    asked.refresh_from_db()
    assert (asked.issued_at, asked.link, asked.linkedtrust_claim_id) == (None, "", "")


def test_no_answer_issues_nothing(client, signed_in, editor, lt):
    lt.fail = TimeoutError("timed out")
    asked = an_ask(signed_in)
    client.force_login(editor)
    assert issue(client, asked).status_code == 502
    asked.refresh_from_db()
    assert asked.issued_at is None


def test_a_claim_with_no_proof_is_deleted_and_nothing_is_issued(client, signed_in, editor, lt):
    lt.read = Answer(200, {"id": 4242})
    asked = an_ask(signed_in)
    client.force_login(editor)
    got = issue(client, asked)
    assert got.status_code == 502 and got.json()["detail"] == "LinkedTrust did not sign the claim"
    assert lt.methods() == ["POST", "GET", "DELETE"]
    asked.refresh_from_db()
    assert asked.issued_at is None and asked.linkedtrust_claim_id == ""


def test_a_second_press_gets_the_same_claim(client, signed_in, editor, lt):
    """A press whose answer was lost, pressed again: LinkedTrust names the first claim."""
    lt.create = Answer(409, {"code": "DUPLICATE_CLAIM", "existingClaim": {"id": 4242}})
    asked = an_ask(signed_in)
    client.force_login(editor)
    assert issue(client, asked).status_code == 200
    asked.refresh_from_db()
    assert asked.linkedtrust_claim_id == "4242"


def test_an_already_issued_request_is_refused_before_anything_is_sent(client, signed_in, editor, lt):
    asked = an_ask(signed_in)
    CertificateRequest.objects.filter(pk=asked.pk).update(
        issued_at=timezone.now(), issued_by=editor, link="https://certs.example/a")
    client.force_login(editor)
    assert issue(client, asked).status_code == 409
    assert lt.seen == []


def test_a_lost_race_is_a_409_and_the_claim_is_not_deleted(client, signed_in, editor, lt, monkeypatch):
    """Someone else issues between the check and the write: this press loses, and the
    claim stays, because theirs may be the same claim."""
    asked = an_ask(signed_in)
    real = linkedtrust.publish

    def publish_then_lose(*args):
        got = real(*args)
        CertificateRequest.objects.filter(pk=asked.pk).update(
            issued_at=timezone.now(), issued_by=editor, link="https://certs.example/other")
        return got

    monkeypatch.setattr(linkedtrust, "publish", publish_then_lose)
    client.force_login(editor)
    got = issue(client, asked)
    assert got.status_code == 409
    assert "DELETE" not in lt.methods()
    asked.refresh_from_db()
    assert (asked.link, asked.linkedtrust_claim_id) == ("https://certs.example/other", "")


def test_a_volunteer_cannot_publish(client, signed_in, other, lt):
    asked = an_ask(signed_in)
    for who in (other, signed_in):
        client.force_login(who)
        assert issue(client, asked).status_code == 403
    assert lt.seen == []


def test_publishing_needs_a_sign_in(client, signed_in, lt):
    assert issue(client, an_ask(signed_in)).status_code == 401
    assert lt.seen == []


def test_the_secret_is_in_no_response_and_no_log(client, signed_in, editor, lt, caplog):
    caplog.set_level(logging.DEBUG)
    lt.create = Answer(500, {"echo": CLIENT_SECRET})
    asked = an_ask(signed_in)
    client.force_login(editor)
    got = issue(client, asked)
    assert CLIENT_SECRET not in got.content.decode() and CLIENT_SECRET not in caplog.text
    lt.create = Answer(201, {"id": 1})
    got = issue(client, asked)
    assert CLIENT_SECRET not in got.content.decode() and CLIENT_SECRET not in caplog.text


def test_the_issue_address_is_the_one_that_was_published():
    assert any(str(p.pattern) == "certificates/requests/<int:pk>/issue/" for p in certificates.urls)


# --- The account is deleted while the claim is published ------------------------

def delete_the_row_after_publishing(monkeypatch, asked):
    real = linkedtrust.publish

    def publish_then_delete(*args):
        got = real(*args)
        CertificateRequest.objects.filter(pk=asked.pk).delete()
        return got

    monkeypatch.setattr(linkedtrust, "publish", publish_then_delete)


def test_a_claim_published_for_an_account_deleted_meanwhile_is_withdrawn(
        client, signed_in, editor, lt, monkeypatch):
    asked = an_ask(signed_in)
    delete_the_row_after_publishing(monkeypatch, asked)
    client.force_login(editor)
    got = issue(client, asked)
    assert got.status_code == 409
    assert "account was deleted" in got.json()["detail"] and "still public" not in got.json()["detail"]
    assert lt.methods()[-1] == "DELETE" and lt.seen[-1][1].endswith("/api/claims/4242")


def test_a_failed_withdrawal_says_the_claim_is_public_and_logs_its_id_only(
        client, signed_in, editor, lt, monkeypatch, caplog):
    asked = an_ask(signed_in)
    delete_the_row_after_publishing(monkeypatch, asked)
    lt.delete = Answer(500, {})
    client.force_login(editor)
    with caplog.at_level(logging.WARNING):
        got = issue(client, asked)
    assert got.status_code == 409
    assert "4242" in got.json()["detail"] and "still public" in got.json()["detail"]
    assert "4242" in caplog.text and signed_in.email not in caplog.text
