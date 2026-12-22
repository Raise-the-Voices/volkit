"""The "Your certificates" section: the card on the page, the read behind it, and
the component that fills it.

The component is JavaScript, so its own rules are checked by a Node test that
runs the real file on a small DOM: tests/certificates_component.test.mjs. The
test below runs it, so one command checks the whole thing.
"""

import re
import subprocess
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.db.models import ProtectedError
from django.utils import timezone

from dashboard import certificates, views
from dashboard.models import Certificate, CertificateRequest, OnboardingState, Task, TaskClaim
from dashboard.onboarding import onboarding_list

pytestmark = pytest.mark.usefixtures("counted_by_tasks")

from conftest import EMBED

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
HOME = ROOT / "dashboards" / "home.json"
CERTS_JS = STATIC / "certificates.js"
CERTS_TEMPLATE = ROOT / "dashboard" / "templates" / "dashboard" / "certificates.html"


@pytest.fixture(scope="module")
def component_tests():
    """The Node test of the component, run once."""
    result = subprocess.run(
        ["node", "--test", "tests/certificates_component.test.mjs"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if result.returncode != 0:
        pytest.fail("the component's own tests failed:\n" + result.stdout + result.stderr)


def case_advocate():
    """The Case Advocate certificate: the migration made it, five tasks."""
    return Certificate.objects.get(slug="case-advocate")


def a_task(counts=True):
    """A task, and whether it counts toward Case Advocate."""
    return Task.objects.create(title="Write the report", description="It is short.",
                               certificate=case_advocate() if counts else None)


def done_task(person, counts=True):
    """A task the person has claimed and finished."""
    claim = TaskClaim.objects.create(user=person, task=a_task(counts))
    claim.completed_at = timezone.now()
    claim.points = 1
    claim.save()
    return claim


def tick_all(client, person):
    """The person says they have done every step of the onboarding list, the
    way the card does it: a tick at a time."""
    client.force_login(person)
    steps, _ = onboarding_list()
    for step in steps:
        tick(client, step["id"])


def tick(client, step, done=True):
    """The person ticks a step of the list, the way the card does."""
    return client.post("/api/me/onboarding/", {"step": step, "done": done},
                       content_type="application/json", **EMBED)


# --- the card on the page ----------------------------------------------------

def test_the_card_is_on_the_page(client, started):
    """The person has done something, so there is a certificate to show."""
    client.force_login(started)
    page = client.get("/").content.decode()
    assert "Your certificates" in page
    assert "<volkit-certificates" in page


def test_the_card_is_not_on_the_page_when_there_is_nothing_to_show(client, started, monkeypatch):
    """A card with nothing to show is not on the page: the server knows before
    it writes the page, so the card never flashes a placeholder and then goes.

    A person who has finished the list always has a certificate, so the page
    is told there is none."""
    monkeypatch.setattr(views, "certificates", lambda user: [])
    client.force_login(started)
    page = client.get("/").content.decode()
    assert "Your certificates" not in page
    assert "<volkit-certificates" not in page


def test_the_card_asks_this_app(client, started):
    """The card talks to this app's own backend, and names no host."""
    client.force_login(started)
    page = client.get("/").content.decode()
    assert "<volkit-certificates data-up=" in page
    js = CERTS_JS.read_text()
    assert "/api/me/certificates/" in js
    assert "http://" not in js and "https://" not in js


def test_signed_out_is_refused(client):
    """The certificates are the signed-in person's own."""
    assert client.get("/api/me/certificates/").status_code in (401, 403)


# --- the read ----------------------------------------------------------------

def test_nothing_done_means_no_certificate(client, person):
    """A person who has started nothing gets no card."""
    client.force_login(person)
    answer = client.get("/api/me/certificates/").json()
    assert answer["certificates"] == []


def test_the_onboarding_certificate_is_not_earned_at_first(client, person):
    """One step ticked, the rest to go: the certificate is not earned yet."""
    steps, _ = onboarding_list()
    OnboardingState.objects.create(user=person, done=[steps[0]["id"]])
    client.force_login(person)
    row = _row(client, "volunteer")
    assert row["state"] == "in_progress"
    assert row["earned_at"] is None
    assert row["progress"] == 1
    assert row["target"] > 1


def test_the_note_says_how_many_steps_are_left(client, person):
    """The card says what is left, in words a person reads."""
    client.force_login(person)
    steps, _ = onboarding_list()
    OnboardingState.objects.create(user=person, done=[steps[0]["id"]])
    row = _row(client, "volunteer")
    left = len(steps) - 1
    assert row["note"] == f"{left} steps remain. Finish it to receive your certificate."


def test_one_step_left_says_one_step(client, person):
    steps, _ = onboarding_list()
    OnboardingState.objects.create(user=person, done=[s["id"] for s in steps[:-1]])
    client.force_login(person)
    row = _row(client, "volunteer")
    assert row["note"] == "One step remains. Finish it to receive your certificate."


def test_the_note_is_the_same_words_the_onboarding_list_uses(client, person):
    """Two cards say the same thing about the certificate, so they say the
    same words: the words live in one place."""
    client.force_login(person)
    steps, _ = onboarding_list()
    OnboardingState.objects.create(user=person, done=[steps[0]["id"]])
    row = _row(client, "volunteer")
    answer = client.get("/api/me/onboarding/").json()
    assert row["note"] == answer["certificate"]["words"]


def test_the_list_finished_says_the_certificate_comes_from_the_team(client, person):
    """The list is finished: the words ask the volunteer to tell the team. They
    do not say a certificate has been issued, because it has not."""
    tick_all(client, person)
    client.force_login(person)
    row = _row(client, "volunteer")
    assert row["note"] == ("All done. Tell us in the volunteer Slack "
                           "and we'll issue your certificate.")


def test_the_list_finished_earns_the_certificate(client, person):
    tick_all(client, person)
    client.force_login(person)
    row = _row(client, "volunteer")
    assert row["state"] == "earned"
    assert row["earned_at"], "the certificate has no date"
    assert row["progress"] == row["target"]


def test_the_date_is_the_moment_the_list_was_finished(client, person):
    """The date is when the person finished the list, not when the row was last
    written to."""
    steps, _ = onboarding_list()
    client.force_login(person)
    for step in steps:
        tick(client, step["id"])
    state = OnboardingState.objects.get(user=person)
    assert state.completed_at is not None
    row = _row(client, "volunteer")
    assert row["earned_at"] == state.completed_at.isoformat()


def test_a_row_written_before_the_list_was_finished_has_no_date(client, person):
    """A person whose list is finished but whose row was never stamped has no
    date to show: the card leaves the line out rather than guessing one."""
    steps, _ = onboarding_list()
    OnboardingState.objects.create(user=person, done=[s["id"] for s in steps])
    client.force_login(person)
    row = _row(client, "volunteer")
    assert row["state"] == "earned"
    assert row["earned_at"] is None


def test_only_the_tasks_that_count_are_counted(client, person):
    """A task that does not count toward a certificate does not count."""
    done_task(person, counts=True)
    done_task(person, counts=False)
    client.force_login(person)
    row = _row(client, "case-advocate")
    assert row["progress"] == 1


def test_a_task_that_is_not_finished_does_not_count(client, person):
    """The certificate is for work that was done, not for work that was taken on."""
    TaskClaim.objects.create(user=person, task=a_task())
    client.force_login(person)
    # A card with nothing to show hides, so there is no card at all.
    assert client.get("/api/me/certificates/").json()["certificates"] == []


def test_five_case_tasks_make_the_certificate_ready_to_ask_for(client, person):
    """Finishing the tasks no longer says "earned": it says the person can ask."""
    for _ in range(case_advocate().tasks_required):
        done_task(person)
    client.force_login(person)
    row = _row(client, "case-advocate")
    assert row["state"] == "ready"
    assert row["progress"] == case_advocate().tasks_required


def test_one_person_s_progress_is_not_another_s(client, person, other):
    """The card is the person's own: the other person's claim is not counted."""
    done_task(other)
    tick_all(client, person)
    client.force_login(person)
    row = _row(client, "case-advocate")
    assert row["progress"] == 0
    assert row["state"] == "in_progress"


def test_every_row_carries_the_same_keys(client, person):
    """The row is built key by key: a field that was not expected is not
    passed on, and a field that is expected is always there."""
    tick_all(client, person)
    client.force_login(person)
    answer = client.get("/api/me/certificates/").json()
    for row in answer["certificates"]:
        assert set(row) == {"id", "name", "state", "note", "earned_at", "progress", "target"}


def test_there_is_no_credential_to_link_to(client, person):
    """This app holds no record of a credential, so it offers no link to one."""
    tick_all(client, person)
    client.force_login(person)
    answer = client.get("/api/me/certificates/").json()
    for row in answer["certificates"]:
        assert "credential_url" not in row
        assert "verifiable" not in row


def _row(client, cert_id):
    """One certificate of the answer."""
    answer = client.get("/api/me/certificates/").json()
    return next(row for row in answer["certificates"] if row["id"] == cert_id)


# --- the card's place in the dashboard --------------------------------------

def test_the_card_is_beside_the_tasks():
    """The certificates take the narrow side of the top row."""
    import json
    cards = json.loads(HOME.read_text())["cards"]
    by_id = {c["id"]: c for c in cards}
    assert int(by_id["do-this-next"]["w"]) == 7
    assert int(by_id["certificates"]["w"]) == 5


# --- the styles ------------------------------------------------------------

def rules(css):
    """The rules of a stylesheet, as (selector, declarations)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [(" ".join(selector.split()), " ".join(declarations.split()))
            for selector, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


def test_the_classes_the_component_uses_are_styled():
    """A class the script puts on the page has a rule in the stylesheet."""
    js = CERTS_JS.read_text()
    css = (STATIC / "dashboard.css").read_text()
    for name in ("cert-list", "cert-item", "cert-seal", "cert-seal-pending",
                 "cert-body", "cert-name", "cert-note", "cert-when",
                 "cert-meter", "cert-meter-fill", "cert-progress"):
        assert name in js, "%s is not used by the script" % name
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


def test_the_classes_the_section_s_own_file_uses_are_styled():
    """The heading and the line under it: the section's own file puts them
    there."""
    template = CERTS_TEMPLATE.read_text()
    css = (STATIC / "dashboard.css").read_text()
    for name in ("cert-section", "cert-head", "cert-heading", "cert-sub"):
        assert name in template, "%s is not used by the section" % name
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


def test_no_size_or_colour_of_the_section_is_written_outside_the_theme():
    """The section's rules name the theme's values, and write none of their own."""
    css = (STATIC / "dashboard.css").read_text()
    for selector, declarations in rules(css):
        if "cert" not in selector:
            continue
        written = re.sub(r"var\([^)]*\)", "", declarations)
        assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", written), \
            "%s writes a colour" % selector
        assert not re.findall(r"\brgba?\(", written), \
            "%s writes an rgb colour" % selector
        assert not re.findall(r"\d*\.?\d+px", written), \
            "%s writes a size" % selector


def test_the_component_writes_no_markup():
    """Dynamic data reaches the page as text, never as markup."""
    js = CERTS_JS.read_text()
    assert "innerHTML" not in js
    assert "insertAdjacentHTML" not in js


@pytest.mark.django_db
def test_a_certificate_somebody_asked_for_cannot_be_deleted(django_user_model):
    certificate = Certificate.objects.create(name="Kept", slug="kept", tasks_required=1)
    CertificateRequest.objects.create(user=django_user_model.objects.create_user("asker"), certificate=certificate)
    with pytest.raises(ProtectedError):
        certificate.delete()
