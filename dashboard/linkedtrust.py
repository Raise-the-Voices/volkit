"""Publishes one public claim on LinkedTrust when staff issue a certificate:
"<this organization> says this person reached <level>".

This is the only place that writes to LinkedTrust. It is the project owner's second
exception to "backends do not call each other", next to dashboard/people.py. LinkedTrust
keeps the claim; this app keeps only its id (CertificateRequest.linkedtrust_claim_id) and
the public link.

A claim is public, so it carries no name and no email: the person's LinkedTrust id (the
sign-in's `sub`), the level or certificate, the date, and the organization.

The write is a server call with a client id and secret, no person's login. LinkedTrust
signs the claim itself, and when signing fails it saves the claim without a `proof`, without
saying so. So the claim is read back, and one with no proof is deleted and reported.

Off unless the client id, the secret and the address are all set. The secret is never
logged, never returned and never in an error."""

import json
import logging
import re
import urllib.error
import urllib.request

from django.conf import settings
from django.utils import timezone

from .logtext import without_emails
from .models import LEVEL_LABELS, Identity
from .net import whole_answer

log = logging.getLogger(__name__)

TIMEOUT = 10
MESSAGE_MAX = 200

# What LinkedTrust gives a claim: a short id, safe to put in a path.
CLAIM_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


# What a claim says about a person, in the words a volunteer reads before they ask, and the
# payload field that carries each. The card's note and the staff page's hint are written from
# these words (tests/test_linkedtrust_consent.py holds them to each other and to `publish`),
# so what is promised is what is sent.
FACT_ID = "your LinkedTrust ID"
FACT_LEVEL = "the level"
FACT_CERTIFICATE = "the certificate's name"
FACT_DATE = "the date"
FIELD_OF = {FACT_ID: "subject", FACT_LEVEL: "object", FACT_CERTIFICATE: "object", FACT_DATE: "effectiveDate"}
# The payload fields that say nothing about the person: what kind of claim it is, how it is
# known, who says it, and the sentence that repeats the level or certificate already counted above.
CONSTANT_FIELDS = {"claim", "statement", "sourceURI", "howKnown", "confidence"}


def facts(levelled):
    """What a claim for this kind of certificate carries about the person."""
    return (FACT_ID, FACT_LEVEL if levelled else FACT_CERTIFICATE, FACT_DATE)


def note(levelled):
    """The sentence shown to a volunteer before they ask (dashboard/static/certificates.js)."""
    a, b, c = facts(levelled)
    return f"When issued, this will be verified publicly on LinkedTrust: {a}, {b} and {c}. No name, no email."


class LinkedTrustError(Exception):
    """Publishing failed. The message is short, fit to show staff, and has no secret."""

    def __init__(self, message):
        super().__init__(_cut(message))


def _cut(text):
    """A message with no secret in it and at most MESSAGE_MAX characters."""
    text = str(text)
    secret = settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET
    if secret:
        text = text.replace(secret, "***")
    return text[:MESSAGE_MAX]


def on():
    """Whether publishing is set up."""
    return all([settings.VOLKIT_LINKEDTRUST_CLIENT_ID, settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET,
                settings.VOLKIT_LINKEDTRUST_URL])


def _base():
    return settings.VOLKIT_LINKEDTRUST_URL


def person_uri(user):
    """The person's address on LinkedTrust, from the id the sign-in gave this app.

    Only a plain number is accepted: the id goes into an address, and an id of another
    shape is not one this app knows how to write there."""
    sub = (Identity.objects.filter(user=user, issuer=settings.OIDC_ISSUER)
           .order_by("id").values_list("sub", flat=True).first())
    if sub is None:
        raise LinkedTrustError("This person has not signed in with LinkedTrust, so there is "
                               "nothing to publish about them. Paste a link instead.")
    if not (sub.isascii() and sub.isdigit()):
        raise LinkedTrustError("This person's LinkedTrust id is not one this app can publish. "
                               "Paste a link instead.")
    return f"{_base()}/user/{sub}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """An answer that moves is an error: the secret is not sent on to another address."""

    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _call(method, path, payload=None, signed=False, timeout=TIMEOUT):
    """One request. Returns (status, parsed JSON or None). Any answer, 4xx and 5xx too,
    is returned; only no answer at all raises."""
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if signed:
        headers["x-lt-client-id"] = settings.VOLKIT_LINKEDTRUST_CLIENT_ID
        headers["x-lt-client-secret"] = settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET
    req = urllib.request.Request(_base() + path, data, headers, method=method)
    try:
        with whole_answer():
            try:
                with _opener.open(req, timeout=timeout) as r:
                    status, raw = r.status, r.read()
            except urllib.error.HTTPError as e:
                status, raw = e.code, e.read()
    except (OSError, ValueError) as e:  # URLError, timeouts, and an answer that broke off
        log.warning("LinkedTrust %s %s: no answer: %s", method, path, _cut(e))
        raise LinkedTrustError("LinkedTrust did not answer.")
    try:
        parsed = json.loads(raw) if raw else None
    except ValueError:
        parsed = None
        if status < 300:
            log.warning("LinkedTrust %s %s answered %s with text that is not JSON", method, path, status)
    if status >= 400:
        log.warning("LinkedTrust %s %s answered %s: %s", method, path, status, _cut(without_emails(raw.decode(errors="replace"))))
    return status, parsed


def _as_id(value):
    """A claim id as text, or None when it is not one."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    text = str(value)
    return text if CLAIM_ID.match(text) else None


def _created_id(data):
    """The id in LinkedTrust's answer to a write, wherever the answer keeps it."""
    if not isinstance(data, dict):
        return None
    claim = data.get("claim")
    for value in (claim.get("id") if isinstance(claim, dict) else None, data.get("id"), data.get("claimId")):
        found = _as_id(value)
        if found:
            return found
    return None


def _existing_id(data):
    """The id of the claim a duplicate refusal points at."""
    existing = data.get("existingClaim") if isinstance(data, dict) else None
    return _as_id(existing.get("id")) if isinstance(existing, dict) else None


def _words(asked):
    """(object, statement) of the claim: the organization, the level or certificate.
    Nothing about the person."""
    site = settings.SITE_NAME
    if asked.level:
        level = LEVEL_LABELS[asked.level]
        return (f"{site} volunteer: {level} level",
                f"Reached {level} level as a volunteer with {site}.")
    name = asked.certificate.name
    return f"{site} volunteer: {name}", f"Completed {name} as a volunteer with {site}."


def _has_proof(claim_id):
    """Whether the claim as the public reads it is signed."""
    status, data = _call("GET", f"/api/claims/{claim_id}")
    if status != 200 or not isinstance(data, dict):
        raise LinkedTrustError("LinkedTrust did not let the claim be read back, so it was not issued.")
    inner = data.get("claim")
    return bool(data.get("proof") or (inner.get("proof") if isinstance(inner, dict) else None))


def _delete(claim_id):
    status, _ = _call("DELETE", f"/api/claims/{claim_id}", signed=True)
    if status >= 300:
        log.warning("LinkedTrust claim %s was not signed and could not be deleted (%s)", claim_id, status)


def share_url(claim_id):
    """A claim's public page: the link of a certificate that was published."""
    return f"{_base()}/api/share/{claim_id}"


def withdraw(claim_id, timeout=TIMEOUT):
    """Take down a public claim this client published: the person's own wish, when they ask
    for their account to be deleted. Returns when the claim is gone, whether this call took it
    down or it was gone already. Raises LinkedTrustError in every other case, and then the
    claim is still there: the caller deletes nothing.

    LinkedTrust's DELETE /api/claims/<id> (its `deleteClaim`) lets the client that issued a
    claim delete it, signed or not; it does not look at the proof. It answers 404 with a
    JSON `{"success": false}` for a claim that does not exist, which is the already-gone case.
    Any other answer, and an answer that is not JSON, is a failure."""
    if not on():
        raise LinkedTrustError("LinkedTrust is not set up.")
    if _as_id(claim_id) is None:
        raise LinkedTrustError("The claim's id is not one this app can use.")
    status, data = _call("DELETE", f"/api/claims/{claim_id}", signed=True, timeout=timeout)
    if 200 <= status < 300:
        return
    if status == 404 and isinstance(data, dict) and data.get("success") is False:
        return
    if status in (401, 403):
        raise LinkedTrustError("LinkedTrust did not let this app withdraw the claim.")
    raise LinkedTrustError(f"LinkedTrust did not withdraw the claim ({status}).")


def publish(asked, origin):
    """Publish the claim for this certificate request. Returns (claim_id, share_url).

    Raises LinkedTrustError, and then nothing is issued. A claim read back with no
    proof is deleted; so is one this call made that cannot be read back, since it may
    be unsigned. The same request published twice gives the same claim: LinkedTrust
    refuses the second as a duplicate and names the first. That one was there before
    this call and may be issued already, so it is not deleted for a failed read."""
    if not on():
        raise LinkedTrustError("LinkedTrust is not set up.")
    obj, statement = _words(asked)
    payload = {
        "subject": person_uri(asked.user),
        "claim": "ACHIEVED",
        "object": obj,
        "statement": statement,
        "sourceURI": origin,
        "howKnown": "FIRST_HAND",
        "confidence": 1,
        "effectiveDate": timezone.now().isoformat(),
    }
    status, data = _call("POST", "/api/claims", payload, signed=True)
    duplicate = status == 409 and isinstance(data, dict) and data.get("code") == "DUPLICATE_CLAIM"
    if duplicate:
        claim_id = _existing_id(data)
    elif status in (200, 201):
        claim_id = _created_id(data)
    else:
        raise LinkedTrustError(f"LinkedTrust refused the claim ({status}).")
    if not claim_id:
        log.warning("LinkedTrust answered %s with no claim id", status)
        raise LinkedTrustError("LinkedTrust did not say which claim it made, so nothing was issued.")
    try:
        signed = _has_proof(claim_id)
    except LinkedTrustError:
        # One this call made may be unsigned, and nothing is issued: take it down. A second
        # press makes it again. A duplicate may be a claim somebody's certificate links to.
        if not duplicate:
            _delete(claim_id)
        raise
    if not signed:
        _delete(claim_id)
        raise LinkedTrustError("LinkedTrust did not sign the claim")
    return claim_id, share_url(claim_id)
