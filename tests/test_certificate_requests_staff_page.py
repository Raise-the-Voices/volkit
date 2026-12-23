"""The staff's page of certificate requests, with LinkedTrust off and on: what the link
field and the button say. The script's own rules are held by a Node test, run here."""

import subprocess
from pathlib import Path

import pytest
from django.utils import timezone

from dashboard import linkedtrust
from dashboard.models import BoardClaim, Certificate, CertificateRequest, Identity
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
    assert "creq-hint" not in page
    assert "(optional)" not in page
    assert "data-publish" not in page


def test_on_the_link_is_optional_and_the_button_publishes(client, editor, open_ask, settings):
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = CLIENT_ID
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = CLIENT_SECRET
    settings.VOLKIT_LINKEDTRUST_URL = BASE
    page = html(client, editor)
    assert ">Issue and publish</button>" in page
    assert "Link to the certificate (optional)" in page
    assert "Leave a link empty to publish on LinkedTrust" in page
    assert "No name, no email." in page
    assert "data-publish" in page


def test_the_hint_is_said_once_above_the_list_however_many_rows_wait(client, editor, person, other, settings):
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = CLIENT_ID
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = CLIENT_SECRET
    settings.VOLKIT_LINKEDTRUST_URL = BASE
    certificate = Certificate.objects.create(name="Case Advocate", slug="advocate")
    for user in (person, other):
        CertificateRequest.objects.create(user=user, certificate=certificate)
    page = html(client, editor)
    assert page.count("Leave a link empty to publish on LinkedTrust") == 1
    assert page.count("Issue and publish</button>") == 2
    assert page.index('id="creq-hint"') < page.index('class="dones-list"')
    # Each link field is described by the one hint.
    assert page.count('aria-describedby="creq-hint creq-error-') == 2


def test_with_nothing_waiting_there_is_no_hint(client, editor, settings):
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = CLIENT_ID
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = CLIENT_SECRET
    settings.VOLKIT_LINKEDTRUST_URL = BASE
    assert "Leave a link empty" not in html(client, editor)


def test_the_page_never_holds_the_secret(client, editor, open_ask, settings):
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = CLIENT_ID
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = CLIENT_SECRET
    settings.VOLKIT_LINKEDTRUST_URL = BASE
    page = html(client, editor)
    assert CLIENT_SECRET not in page and CLIENT_ID not in page


def test_the_staff_see_the_board_work_behind_a_level(client, editor, person):
    certificate = Certificate.objects.create(name="Levelled", slug="levelled", silver_points=2,
                                             gold_points=3, platinum_points=5)
    CertificateRequest.objects.create(user=person, certificate=certificate, level="silver")
    BoardClaim.objects.create(user=person, item="board:sudan:task:4", title="Confirm with Jihad",
                              done_at=timezone.now(), points=2)
    BoardClaim.objects.create(user=person, item="board:sudan:task:5", title="Still open")
    page = html(client, editor)
    assert "Task board: Confirm with Jihad [sudan:task:4] (2 points)" in page
    assert "Still open" not in page
    assert "No finished task is left on record." not in page
