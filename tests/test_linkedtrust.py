"""Publishing one public claim on LinkedTrust: what is sent, what is checked on the way
back, and what is never sent. Nothing here reaches a network: tests/linkedtrust_fake.py
stands in for LinkedTrust."""

from types import SimpleNamespace

import io
import json
import logging
import urllib.error

import pytest
from django.contrib.auth import get_user_model

from dashboard import linkedtrust
from dashboard.models import Certificate, CertificateRequest, Identity

from linkedtrust_fake import BASE, CLIENT_ID, CLIENT_SECRET, Answer, FakeLinkedTrust

ORIGIN = "https://dash.example"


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
def volunteer(db):
    user = get_user_model().objects.create_user(
        username="ann@example.com", email="ann@example.com", first_name="Ann Secretname")
    Identity.objects.create(user=user, issuer=BASE, sub="42")
    return user


def ask(user, level="gold", name="Case Advocate"):
    certificate = Certificate.objects.create(name=name, slug=f"c-{level or 'plain'}")
    return CertificateRequest.objects.create(user=user, certificate=certificate, level=level)


# --- Off ------------------------------------------------------------------------

def test_it_is_off_unless_all_three_settings_are_set(settings):
    assert linkedtrust.on() is False
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = "a"
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = "b"
    settings.VOLKIT_LINKEDTRUST_URL = ""
    assert linkedtrust.on() is False
    settings.VOLKIT_LINKEDTRUST_URL = BASE
    assert linkedtrust.on() is True
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = ""
    assert linkedtrust.on() is False


def test_the_address_falls_back_to_the_sign_in_issuer(settings):
    """settings.py is read as the deploy reads it: no own address, the issuer's."""
    assert settings.VOLKIT_LINKEDTRUST_URL == settings.LINKEDTRUST_URL == settings.OIDC_ISSUER


# --- The claim ------------------------------------------------------------------

def test_a_levelled_claim_is_sent_exactly_with_the_headers(lt, volunteer):
    asked = ask(volunteer)
    claim_id, share = linkedtrust.publish(asked, ORIGIN)
    assert (claim_id, share) == ("4242", f"{BASE}/api/share/4242")
    method, url, headers, body = lt.seen[0]
    assert (method, url) == ("POST", f"{BASE}/api/claims")
    assert headers["x-lt-client-id"] == CLIENT_ID
    assert headers["x-lt-client-secret"] == CLIENT_SECRET
    assert headers["content-type"] == "application/json"
    effective = body.pop("effectiveDate")
    assert effective.startswith("20") and "T" in effective
    assert body == {
        "subject": f"{BASE}/user/42",
        "claim": "ACHIEVED",
        "object": "Raise the Voices volunteer: Gold level",
        "statement": "Reached Gold level as a volunteer with Raise the Voices.",
        "sourceURI": ORIGIN,
        "howKnown": "FIRST_HAND",
        "confidence": 1,
    }


def test_a_claim_for_a_certificate_with_no_level_names_the_certificate(lt, volunteer):
    linkedtrust.publish(ask(volunteer, level=""), ORIGIN)
    body = lt.seen[0][3]
    assert body["object"] == "Raise the Voices volunteer: Case Advocate"
    assert body["statement"] == "Completed Case Advocate as a volunteer with Raise the Voices."


def test_no_name_and_no_email_is_sent(lt, volunteer):
    linkedtrust.publish(ask(volunteer), ORIGIN)
    sent = json.dumps(lt.seen[0][3]).lower()
    for private in ("secretname", "ann", "example.com", "@"):
        assert private not in sent.replace("raise the voices", "").replace("dash.example", "").replace("lt.example", "")


def test_the_claim_is_read_back_without_the_secret(lt, volunteer):
    linkedtrust.publish(ask(volunteer), ORIGIN)
    method, url, headers, _ = lt.seen[1]
    assert (method, url) == ("GET", f"{BASE}/api/claims/4242")
    assert "x-lt-client-secret" not in headers and "x-lt-client-id" not in headers


@pytest.mark.parametrize("answer", [
    {"claim": {"id": "abc-1"}}, {"id": "abc-1"}, {"claimId": "abc-1"}, {"claim": {"id": "abc-1"}, "id": 9},
])
def test_the_id_is_taken_from_where_the_answer_keeps_it(lt, volunteer, answer):
    lt.create = Answer(200, answer)
    assert linkedtrust.publish(ask(volunteer), ORIGIN)[0] == "abc-1"


def test_a_proof_inside_the_claim_counts(lt, volunteer):
    lt.read = Answer(200, {"claim": {"id": 1, "proof": "sig"}})
    assert linkedtrust.publish(ask(volunteer), ORIGIN)[0] == "4242"


# --- It fails closed ------------------------------------------------------------

@pytest.mark.parametrize("answer", [{}, {"claim": {}}, {"ok": True}, [], {"id": ""}, {"id": "a/b"},
                                    {"id": "../x"}, {"id": None}, {"id": True}, {"id": "x" * 65}])
def test_no_usable_id_in_the_answer_fails_and_publishes_nothing_more(lt, volunteer, answer):
    lt.create = Answer(201, answer)
    with pytest.raises(linkedtrust.LinkedTrustError, match="did not say which claim"):
        linkedtrust.publish(ask(volunteer), ORIGIN)
    assert lt.methods() == ["POST"]


@pytest.mark.parametrize("read", [Answer(200, {"id": 4242}), Answer(200, {"id": 4242, "proof": ""}),
                                  Answer(200, {"claim": {"proof": None}}), Answer(200, {"proof": {}})])
def test_a_claim_with_no_proof_is_deleted_and_refused(lt, volunteer, read):
    lt.read = read
    with pytest.raises(linkedtrust.LinkedTrustError, match="did not sign the claim"):
        linkedtrust.publish(ask(volunteer), ORIGIN)
    assert lt.methods() == ["POST", "GET", "DELETE"]
    method, url, headers, _ = lt.seen[2]
    assert url == f"{BASE}/api/claims/4242"
    assert headers["x-lt-client-secret"] == CLIENT_SECRET


def test_a_failed_delete_still_refuses(lt, volunteer):
    lt.read = Answer(200, {"id": 4242})
    lt.delete = Answer(500, {})
    with pytest.raises(linkedtrust.LinkedTrustError, match="did not sign"):
        linkedtrust.publish(ask(volunteer), ORIGIN)


def test_a_claim_that_cannot_be_read_back_is_refused(lt, volunteer):
    lt.read = Answer(404, {})
    with pytest.raises(linkedtrust.LinkedTrustError, match="read back"):
        linkedtrust.publish(ask(volunteer), ORIGIN)


def test_a_duplicate_is_the_claim_that_is_already_there(lt, volunteer):
    lt.create = Answer(409, {"code": "DUPLICATE_CLAIM", "existingClaim": {"id": 77}})
    lt.read = Answer(200, {"id": 77, "proof": "sig"})
    assert linkedtrust.publish(ask(volunteer), ORIGIN) == ("77", f"{BASE}/api/share/77")
    assert lt.seen[1][1] == f"{BASE}/api/claims/77"


@pytest.mark.parametrize("read", [Answer(500, {}), Answer(404, {}), Answer(200, b"not json")])
def test_a_duplicate_that_cannot_be_read_back_is_refused_and_not_deleted(lt, volunteer, read):
    """It was there before this call, and may be the page of a certificate already issued."""
    lt.create = Answer(409, {"code": "DUPLICATE_CLAIM", "existingClaim": {"id": 77}})
    lt.read = read
    with pytest.raises(linkedtrust.LinkedTrustError, match="read back"):
        linkedtrust.publish(ask(volunteer), ORIGIN)
    assert lt.methods() == ["POST", "GET"]


def test_a_duplicate_read_back_with_no_proof_is_deleted_and_refused(lt, volunteer):
    lt.create = Answer(409, {"code": "DUPLICATE_CLAIM", "existingClaim": {"id": 77}})
    lt.read = Answer(200, {"id": 77})
    with pytest.raises(linkedtrust.LinkedTrustError, match="did not sign"):
        linkedtrust.publish(ask(volunteer), ORIGIN)
    assert lt.methods() == ["POST", "GET", "DELETE"]


def test_another_409_is_a_refusal(lt, volunteer):
    lt.create = Answer(409, {"code": "SOMETHING_ELSE"})
    with pytest.raises(linkedtrust.LinkedTrustError, match="refused"):
        linkedtrust.publish(ask(volunteer), ORIGIN)


@pytest.mark.parametrize("answer", [Answer(500, {"error": "boom"}), Answer(401, {}), Answer(400, {}),
                                    Answer(302, b""), Answer(201, b"<html>not json</html>")])
def test_an_error_or_unreadable_answer_is_a_refusal(lt, volunteer, answer):
    lt.create = answer
    with pytest.raises(linkedtrust.LinkedTrustError):
        linkedtrust.publish(ask(volunteer), ORIGIN)
    assert lt.methods() == ["POST"]


@pytest.mark.parametrize("error", [TimeoutError("timed out"), urllib.error.URLError("down"), OSError("reset")])
def test_no_answer_at_all_is_a_refusal(lt, volunteer, error):
    lt.fail = error
    with pytest.raises(linkedtrust.LinkedTrustError, match="did not answer"):
        linkedtrust.publish(ask(volunteer), ORIGIN)


def test_the_request_does_not_follow_a_redirect():
    """A secret sent in a header must not follow an answer to another address."""
    handler = linkedtrust._NoRedirect()
    assert handler.redirect_request(object(), io.BytesIO(), 302, "Found", {}, "https://elsewhere.example") is None


# --- Whom it is about -----------------------------------------------------------

def test_a_person_with_no_linkedtrust_sign_in_is_refused_with_nothing_sent(lt, db):
    stranger = get_user_model().objects.create_user(username="s@example.com", email="s@example.com")
    with pytest.raises(linkedtrust.LinkedTrustError, match="not signed in with LinkedTrust"):
        linkedtrust.publish(ask(stranger), ORIGIN)
    assert lt.seen == []


@pytest.mark.parametrize("sub", ["abc", "4a", "-4", "4.2", " 42", "", "٤٢", "42/../x"])
def test_an_id_that_is_not_a_plain_number_is_refused_with_nothing_sent(lt, db, sub):
    user = get_user_model().objects.create_user(username="x@example.com", email="x@example.com")
    Identity.objects.create(user=user, issuer=BASE, sub=sub)
    with pytest.raises(linkedtrust.LinkedTrustError, match="not one this app can publish"):
        linkedtrust.publish(ask(user), ORIGIN)
    assert lt.seen == []


def test_an_id_from_another_issuer_is_not_this_providers(lt, db):
    user = get_user_model().objects.create_user(username="x@example.com", email="x@example.com")
    Identity.objects.create(user=user, issuer="https://other.example", sub="42")
    with pytest.raises(linkedtrust.LinkedTrustError, match="not signed in"):
        linkedtrust.publish(ask(user), ORIGIN)


def test_publishing_with_it_off_sends_nothing(db, volunteer, monkeypatch):
    fake = FakeLinkedTrust()
    monkeypatch.setattr(linkedtrust, "_opener", fake)
    with pytest.raises(linkedtrust.LinkedTrustError):
        linkedtrust.publish(ask(volunteer), ORIGIN)
    assert fake.seen == []


# --- The secret -----------------------------------------------------------------

def test_the_secret_is_in_no_error_and_no_log(lt, volunteer, caplog):
    caplog.set_level(logging.DEBUG)
    lt.create = Answer(500, {"echo": CLIENT_SECRET})
    with pytest.raises(linkedtrust.LinkedTrustError) as raised:
        linkedtrust.publish(ask(volunteer), ORIGIN)
    assert CLIENT_SECRET not in str(raised.value)
    assert CLIENT_SECRET not in caplog.text
    assert CLIENT_ID not in str(raised.value)


def test_a_message_is_cut_to_200_characters(settings):
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = CLIENT_SECRET
    assert len(str(linkedtrust.LinkedTrustError("x" * 500))) == 200
    assert CLIENT_SECRET not in str(linkedtrust.LinkedTrustError(f"a {CLIENT_SECRET} b"))


def test_a_claim_that_cannot_be_read_back_is_deleted(monkeypatch):
    deleted = []
    monkeypatch.setattr(linkedtrust, "on", lambda: True)
    monkeypatch.setattr(linkedtrust, "_words", lambda asked: ("o", "s"))
    monkeypatch.setattr(linkedtrust, "person_uri", lambda user: "https://lt.example/user/1")
    monkeypatch.setattr(linkedtrust, "_call", lambda *a, **k: (201, {}))
    monkeypatch.setattr(linkedtrust, "_created_id", lambda data: 7)
    monkeypatch.setattr(linkedtrust, "_delete", deleted.append)

    def unreadable(claim_id):
        raise linkedtrust.LinkedTrustError("no")

    monkeypatch.setattr(linkedtrust, "_has_proof", unreadable)
    with pytest.raises(linkedtrust.LinkedTrustError):
        linkedtrust.publish(SimpleNamespace(user=None), "https://here.example")
    assert deleted == [7]
