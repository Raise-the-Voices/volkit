"""The download on the "Your data" page: one person's file holds that person's rows and no one
else's, leaves out what it must, and a relation added to the account later cannot be forgotten."""

import json

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from dashboard import mydownload
from dashboard.models import (BoardClaim, Certificate, CertificateRequest, CompanyAsk, CompanyAskDraft,
                              CompanyAskShare, DashLayout, DeletionRequest, Identity, OnboardingState,
                              PostShare, ShareablePost, Task, TaskClaim, VolunteerMilestone)

URL = "/me/data/download/"


def populate(user, tag, staff=None):
    """One row of every kind this app keeps about `user`; every text carries `tag`."""
    Identity.objects.create(user=user, issuer="https://lt.example", sub=f"sub-{tag}")
    VolunteerMilestone.objects.create(user=user, first_signed_in_at="2026-01-01T00:00:00Z",
                                      first_sign_in_estimated=True, first_claimed_at="2026-01-02T00:00:00Z")
    OnboardingState.objects.create(user=user, done=[f"step-{tag}"], ticked_at={f"step-{tag}": "2026-01-01T00:00:00Z"})
    DashLayout.objects.create(user=user, dashboard=f"home{tag}", layout={"order": [f"card-{tag}"]})
    task = Task.objects.create(title=f"Task {tag}", points=2)
    TaskClaim.objects.create(user=user, task=task, completed_at="2026-01-02T00:00:00Z", points=2)
    BoardClaim.objects.create(user=user, item=f"board:p:task:{tag}", title=f"Board {tag}",
                              done_at="2026-01-02T00:00:00Z", points=5)
    cert = Certificate.objects.create(name=f"Cert {tag}", slug=f"c{tag}")
    CertificateRequest.objects.create(
        user=user, certificate=cert, level="", issued_at="2026-01-03T00:00:00Z", issued_by=staff,
        link=f"https://lt.example/api/share/{tag}", linkedtrust_claim_id=f"id{tag}")
    post = ShareablePost.objects.create(author="A", summary=f"Post {tag}", source_url="https://example.org/p")
    PostShare.objects.create(user=user, post=post)
    ask = CompanyAsk.objects.create(company=f"Company {tag}", quote="q")
    CompanyAskDraft.objects.create(user=user, ask=ask, text=f"My own words {tag}")
    CompanyAskShare.objects.create(user=user, ask=ask)
    DeletionRequest.objects.create(user=user, withdraw_claims=True)


def fetch(client, user):
    client.force_login(user)
    got = client.get(URL)
    return got, json.loads(got.content)


def test_signed_out_is_sent_to_sign_in(client, db):
    got = client.get(URL)
    assert got.status_code == 302 and got["Location"].startswith("/auth/login/")


def test_the_file_is_a_json_attachment_that_is_not_kept(client, person):
    got, data = fetch(client, person)
    assert got.status_code == 200 and got["Content-Type"].startswith("application/json")
    assert got["Content-Disposition"].startswith('attachment; filename="my-data-')
    assert got["Cache-Control"] == "no-store"
    assert "a@example.com" not in got["Content-Disposition"]
    assert data["account"]["email"] == "a@example.com"


def test_no_cors_header_is_sent_even_to_an_allowed_origin(client, person):
    client.force_login(person)
    got = client.get(URL, HTTP_ORIGIN="https://cards.example")
    assert not [h for h in got.headers if h.lower().startswith("access-control-")]


def test_a_write_method_is_refused(client, person):
    client.force_login(person)
    assert client.post(URL).status_code == 405


def test_the_file_holds_everything_kept_about_the_person(client, person, other):
    populate(person, "mine", staff=other)
    got, data = fetch(client, person)
    assert data["account"] == {"name": "", "email": "a@example.com", "username": "a@example.com",
                               "joined": data["account"]["joined"], "last_sign_in": data["account"]["last_sign_in"],
                               "is_staff": False}
    assert data["identities"] == [{"issuer": "https://lt.example", "sub": "sub-mine"}]
    assert data["onboarding"]["steps_done"] == ["step-mine"]
    assert data["dashboard_layouts"][0]["layout"] == {"order": ["card-mine"]}
    assert data["task_claims"][0]["task"] == "Task mine" and data["task_claims"][0]["points"] == 2
    assert data["board_claims"][0]["title"] == "Board mine" and data["board_claims"][0]["points"] == 5
    assert data["points_total"] == 7
    req = data["certificate_requests"][0]
    assert req["certificate"] == "Cert mine" and req["linkedtrust_claim_id"] == "idmine"
    assert set(req) == {"certificate", "level", "requested_at", "issued_at", "link", "rejected_at",
                        "reject_reason", "linkedtrust_claim_id"}
    assert data["post_shares"][0]["post"] == "Post mine"
    assert data["company_ask_drafts"][0] == {"company": "Company mine", "text": "My own words mine",
                                             "updated_at": data["company_ask_drafts"][0]["updated_at"]}
    assert data["company_ask_shares"][0]["company"] == "Company mine"
    assert data["deletion_request"]["withdraw_claims"] is True
    assert "LinkedTrust" in data["not_in_this_file"] and "Ghost" in data["not_in_this_file"]


def test_one_persons_file_never_holds_another_persons_data(client, person, other):
    populate(person, "mine", staff=other)
    populate(other, "theirs", staff=person)
    got, data = fetch(client, person)
    text = got.content.decode()
    assert "mine" in text
    assert "theirs" not in text and "s@example.com" not in text and "sub-theirs" not in text


def test_what_must_stay_out_is_out(client, person, other):
    person.set_password("hunter2-secret")
    person.save()
    populate(person, "mine", staff=other)
    client.force_login(person)
    client.get("/")  # a session exists
    got = client.get(URL)
    text = got.content.decode()
    assert "password" not in text and "pbkdf2" not in text and client.session.session_key not in text
    assert "issued_by" not in text and "rejected_by" not in text and "s@example.com" not in text


def test_the_pending_request_is_null_without_one(client, person):
    _, data = fetch(client, person)
    assert data["deletion_request"] is None and data["onboarding"] is None and data["task_claims"] == []


def test_the_number_of_queries_does_not_grow_with_the_rows(client, person, other):
    populate(person, "n0", staff=other)
    client.force_login(person)
    with CaptureQueriesContext(connection) as few:
        client.get(URL)
    for n in range(3):
        task = Task.objects.create(title=f"More {n}")
        TaskClaim.objects.create(user=person, task=task)
        BoardClaim.objects.create(user=person, item=f"board:p:task:x{n}", title="x")
    with CaptureQueriesContext(connection) as many:
        client.get(URL)
    assert len(many) == len(few)


def test_nothing_leaves_the_app_to_make_the_file(client, person, monkeypatch):
    import urllib.request
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", lambda *a, **k: pytest.fail("a network call"))
    fetch(client, person)


# The guard: a relation that points at the account is in the file, or is left out with a reason.

def test_every_relation_to_the_account_is_exported_or_excluded_with_a_reason():
    found = mydownload.relations()
    decided = set(mydownload.EXPORTED) | set(mydownload.EXCLUDED)
    assert found == decided, (
        f"Relations to the account that the download does not decide: {sorted(found - decided)}. "
        f"Export them in dashboard/mydownload.py, or add them to EXCLUDED with a reason. "
        f"Decided but gone: {sorted(decided - found)}.")
    assert not set(mydownload.EXPORTED) & set(mydownload.EXCLUDED)
    assert all(reason.strip() for reason in mydownload.EXCLUDED.values())


def test_every_exported_relation_really_appears_in_the_file(client, person, other):
    populate(person, "mine", staff=other)
    _, data = fetch(client, person)
    for relation, key in mydownload.EXPORTED.items():
        assert key in data, relation
        assert data[key], f"{relation} is promised under {key!r} but the file holds nothing there"
