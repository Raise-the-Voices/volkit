"""What a volunteer is told before they ask is what is sent. The words come from one list
(dashboard/linkedtrust.py: FACT_*, FIELD_OF, `note`); these tests fail when the card's
sentence, the staff hint, or the payload drifts from it."""

import re
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model

from dashboard import linkedtrust
from dashboard.models import Certificate, CertificateRequest, Identity

from linkedtrust_fake import BASE, CLIENT_ID, CLIENT_SECRET, FakeLinkedTrust

ROOT = Path(__file__).resolve().parents[1]
CARD_JS = (ROOT / "dashboard" / "static" / "certificates.js").read_text()
STAFF_PAGE = ROOT / "dashboard" / "templates" / "dashboard" / "certificate_requests.html"


@pytest.fixture
def sent(settings, monkeypatch, db):
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = CLIENT_ID
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = CLIENT_SECRET
    settings.VOLKIT_LINKEDTRUST_URL = BASE
    settings.OIDC_ISSUER = BASE
    fake = FakeLinkedTrust()
    monkeypatch.setattr(linkedtrust, "_opener", fake)
    user = get_user_model().objects.create_user(username="a@example.com", email="a@example.com", first_name="Ann")
    Identity.objects.create(user=user, issuer=BASE, sub="42")

    def publish(level):
        certificate = Certificate.objects.create(name="Case Advocate", slug=f"c{len(fake.seen)}{level}")
        linkedtrust.publish(CertificateRequest.objects.create(user=user, certificate=certificate, level=level),
                            "https://dash.example")
    return publish, fake


def last_post(fake):
    return next(body for method, _, _, body in reversed(fake.seen) if method == "POST")


def test_the_sentences_are_exactly_these():
    assert linkedtrust.note(True) == ("When issued, this will be verified publicly on LinkedTrust: "
                                      "your LinkedTrust ID, the level and the date. No name, no email.")
    assert linkedtrust.note(False) == ("When issued, this will be verified publicly on LinkedTrust: "
                                       "your LinkedTrust ID, the certificate's name and the date. No name, no email.")


def test_the_card_js_writes_the_servers_sentence_for_both_kinds():
    """Rebuild the card's sentence from its source, and hold it to `note`."""
    start = CARD_JS.index("consent.textContent")
    code = CARD_JS[start:CARD_JS.index(";\n", start)]
    head = re.search(r"= '([^']*)'", code).group(1)
    level = re.search(r"\? '([^']*)' :", code).group(1)
    other = re.search(r": '((?:[^'\\]|\\.)*)'\)", code).group(1).replace("\\'", "'")
    tail = re.search(r"\+ '([^']*)'$", code).group(1)
    assert head + level + tail == linkedtrust.note(True)
    assert head + other + tail == linkedtrust.note(False)


@pytest.mark.parametrize("level", ["gold", ""])
def test_what_is_sent_is_what_is_promised(sent, level):
    publish, fake = sent
    publish(level)
    body = last_post(fake)
    promised = linkedtrust.facts(bool(level))
    # Every field of the payload is either a promised fact's field or declared as saying nothing about the person.
    assert set(body) == {linkedtrust.FIELD_OF[fact] for fact in promised} | linkedtrust.CONSTANT_FIELDS
    # The level is in the claim exactly when the note says so; the certificate's name the same.
    assert ("Gold" in body["object"]) == (linkedtrust.FACT_LEVEL in promised)
    assert ("Case Advocate" in body["object"]) == (linkedtrust.FACT_CERTIFICATE in promised)
    # The date is the only date, and the id the only thing about the person.
    assert body["subject"] == f"{BASE}/user/42" and body["effectiveDate"]
    assert "Ann" not in str(body) and "example.com" not in str(body)


def test_the_staff_hint_names_every_fact_the_note_can_name():
    hint = re.search(r'id="creq-hint">(.*?)</p>', STAFF_PAGE.read_text()).group(1)
    for words in ("LinkedTrust ID", "the level", "the certificate's name", "the date", "No name, no email."):
        assert words in hint
