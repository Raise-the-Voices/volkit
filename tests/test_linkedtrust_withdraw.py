"""Withdrawing a public claim: gone, already gone, refused, no answer, and not set up.
Nothing here reaches a network: the stand-in answers."""

import pytest

from dashboard import linkedtrust
from dashboard.linkedtrust import LinkedTrustError

from linkedtrust_fake import BASE, CLIENT_ID, CLIENT_SECRET, Answer, FakeLinkedTrust


@pytest.fixture
def lt(settings, monkeypatch):
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = CLIENT_ID
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = CLIENT_SECRET
    settings.VOLKIT_LINKEDTRUST_URL = BASE
    fake = FakeLinkedTrust()
    monkeypatch.setattr(linkedtrust, "_opener", fake)
    return fake


def test_a_claim_is_deleted_with_the_clients_own_credentials(lt):
    linkedtrust.withdraw("4242")
    method, url, headers, _ = lt.seen[0]
    assert (method, url) == ("DELETE", f"{BASE}/api/claims/4242")
    assert headers["x-lt-client-id"] == CLIENT_ID and headers["x-lt-client-secret"] == CLIENT_SECRET


def test_a_claim_that_is_already_gone_counts_as_withdrawn(lt):
    lt.delete = Answer(404, {"success": False, "error": "Claim not found"})
    linkedtrust.withdraw("4242")


@pytest.mark.parametrize("answer", [
    Answer(404, b"<html>Not found</html>"),        # a proxy's page, not LinkedTrust's answer
    Answer(404, {"error": "x"}),
    Answer(403, {"success": False, "code": "DELETE_FORBIDDEN"}),
    Answer(401, {}),
    Answer(500, {"success": False}),
])
def test_any_other_answer_leaves_the_claim_and_raises(lt, answer):
    lt.delete = answer
    with pytest.raises(LinkedTrustError):
        linkedtrust.withdraw("4242")


def test_no_answer_raises(lt):
    lt.fail = TimeoutError("timed out")
    with pytest.raises(LinkedTrustError, match="did not answer"):
        linkedtrust.withdraw("4242")


def test_not_set_up_raises_and_sends_nothing(lt, settings):
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = ""
    with pytest.raises(LinkedTrustError, match="not set up"):
        linkedtrust.withdraw("4242")
    assert lt.seen == []


@pytest.mark.parametrize("bad", ["", "../x", "4 2", "a" * 65])
def test_an_id_that_is_not_an_id_is_never_put_in_an_address(lt, bad):
    with pytest.raises(LinkedTrustError):
        linkedtrust.withdraw(bad)
    assert lt.seen == []


def test_the_secret_is_not_in_the_error(lt):
    lt.delete = Answer(500, {"echo": CLIENT_SECRET})
    with pytest.raises(LinkedTrustError) as e:
        linkedtrust.withdraw("4242")
    assert CLIENT_SECRET not in str(e.value)
