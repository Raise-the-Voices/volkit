"""The staff's page of certificate requests, with LinkedTrust off and on: what the link
field and the button say. The script's own rules are held by a Node test, run here."""

import subprocess
from pathlib import Path

import pytest

from dashboard import linkedtrust
from dashboard.models import Certificate, CertificateRequest, Identity
from linkedtrust_fake import BASE, CLIENT_ID, CLIENT_SECRET

ROOT = Path(__file__).resolve().parents[1]
PAGE = "/certificates/requests/"


@pytest.fixture(scope="module")
def script_tests():
    result = subprocess.run(["node", "--test", "tests/certificate_requests.test.mjs"],
                            cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        pytest.fail("the script's own tests failed:\n" + result.stdout + result.stderr)


@pytest.fixture
def open_ask(person):
    certificate = Certificate.objects.create(name="Case Advocate", slug="advocate")
    return CertificateRequest.objects.create(user=person, certificate=certificate)


def html(client, editor):
    client.force_login(editor)
    return client.get(PAGE).content.decode()


def test_the_script_is_held_by_its_own_tests(script_tests):
    pass


def test_off_the_button_says_issue_and_nothing_mentions_linkedtrust(client, editor, open_ask):
    page = html(client, editor)
    assert ">Issue</button>" in page
    assert "Issue and publish" not in page
    assert "LinkedTrust" not in page
    assert "(optional)" not in page
    assert "data-publish" not in page


def test_on_the_link_is_optional_and_the_button_publishes(client, editor, open_ask, settings):
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = CLIENT_ID
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = CLIENT_SECRET
    settings.VOLKIT_LINKEDTRUST_URL = BASE
    page = html(client, editor)
    assert ">Issue and publish</button>" in page
    assert "Link to the certificate (optional)" in page
    assert "Leave the link empty to publish on LinkedTrust" in page
    assert "No name, no email." in page
    assert "data-publish" in page


def test_the_page_never_holds_the_secret(client, editor, open_ask, settings):
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = CLIENT_ID
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = CLIENT_SECRET
    settings.VOLKIT_LINKEDTRUST_URL = BASE
    page = html(client, editor)
    assert CLIENT_SECRET not in page and CLIENT_ID not in page
