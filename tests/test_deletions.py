"""/people/deletions/: a superuser carries out the deletions people asked for. Nothing is
deleted before the claims have come down, and nothing is deleted twice or by mistake."""

import logging

import pytest
from django.contrib.admin.models import DELETION, LogEntry
from django.contrib.auth import get_user_model
from django.test import Client

from dashboard import deletions, linkedtrust
from dashboard.models import (BoardClaim, Certificate, CertificateRequest, DeletionRequest, Identity, Task,
                              TaskClaim)

from conftest import finished_list
from linkedtrust_fake import BASE, CLIENT_ID, CLIENT_SECRET, Answer, FakeLinkedTrust

PAGE = "/people/deletions/"
User = get_user_model()


@pytest.fixture
def lt(settings, monkeypatch):
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = CLIENT_ID
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = CLIENT_SECRET
    settings.VOLKIT_LINKEDTRUST_URL = BASE
    fake = FakeLinkedTrust()
    monkeypatch.setattr(linkedtrust, "_opener", fake)
    return fake


@pytest.fixture
def root(db):
    return finished_list(User.objects.create_user("root@example.com", "root@example.com",
                                                  is_staff=True, is_superuser=True))


@pytest.fixture
def boss(client, root):
    client.force_login(root)
    return client


def asked(user, withdraw=False, claims=()):
    """A waiting request, with finished work and one public claim per id in `claims`."""
    task = Task.objects.create(title=f"Task of {user.pk}", points=4)
    TaskClaim.objects.create(user=user, task=task, completed_at="2026-01-02T00:00:00Z", points=4)
    BoardClaim.objects.create(user=user, item=f"board:p:task:{user.pk}", title="B",
                              done_at="2026-01-02T00:00:00Z", points=1)
    for n, claim_id in enumerate(claims):
        cert = Certificate.objects.create(name=f"C{user.pk}-{n}", slug=f"c{user.pk}-{n}")
        CertificateRequest.objects.create(user=user, certificate=cert, issued_at="2026-01-03T00:00:00Z",
                                          link=f"{BASE}/api/share/{claim_id}", linkedtrust_claim_id=claim_id)
    return DeletionRequest.objects.create(user=user, withdraw_claims=withdraw)


def delete(client, request):
    return client.post(PAGE, {"request_id": request.pk}, follow=True)


# --- who may open it ---------------------------------------------------------

def test_signed_out_is_sent_to_sign_in(client, db):
    got = client.get(PAGE)
    assert got.status_code == 302 and got["Location"].startswith("/auth/login/")


@pytest.mark.parametrize("make", [dict(), dict(is_staff=True)])
def test_a_volunteer_and_a_staff_member_are_refused(client, db, make):
    user = User.objects.create_user("p@example.com", "p@example.com", **make)
    victim = User.objects.create_user("v@example.com", "v@example.com")
    waiting = asked(victim)
    client.force_login(user)
    assert client.get(PAGE).status_code == 403
    assert client.post(PAGE, {"request_id": waiting.pk}).status_code == 403
    assert User.objects.filter(pk=victim.pk).exists()


def test_a_superuser_reads_the_list_oldest_first(boss, db):
    first = asked(User.objects.create_user("a@example.com", "a@example.com", first_name="Ann"))
    second = asked(User.objects.create_user("b@example.com", "b@example.com"))
    html = boss.get(PAGE).content.decode()
    assert html.index("a@example.com") < html.index("b@example.com")
    assert "Ann, a@example.com" in html and "1 finished task, 5 points" not in html  # 2 finished: task and board
    assert "2 finished tasks, 5 points" in html
    assert f"?confirm={first.pk}" in html and f"?confirm={second.pk}" in html
    assert "Places to clean by hand" in html and "Note these down before deleting" in html


def test_the_list_costs_the_same_with_more_requests(boss, db):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    asked(User.objects.create_user("a@example.com", "a@example.com"))
    with CaptureQueriesContext(connection) as one:
        boss.get(PAGE)
    for n in range(4):
        asked(User.objects.create_user(f"x{n}@example.com", f"x{n}@example.com"))
    with CaptureQueriesContext(connection) as many:
        boss.get(PAGE)
    assert len(many) == len(one)


def test_an_empty_list_says_so(boss):
    assert "No account deletion is waiting." in boss.get(PAGE).content.decode()


def test_the_checklist_links_where_the_address_is_known(boss, settings):
    settings.VOLKIT_CRM_URL = "https://crm.example"
    settings.VOLKIT_TASK_BOARD_URL = ""
    settings.VOLKIT_GHOST_URL = "https://news.example"
    asked(User.objects.create_user("a@example.com", "a@example.com"))
    html = boss.get(PAGE).content.decode()
    assert 'href="https://crm.example"' in html and 'href="https://news.example/ghost/"' in html
    assert "Task board</a>" not in html and "Task board: remove them" in html


def test_it_asks_before_it_deletes(boss, db):
    victim = User.objects.create_user("v@example.com", "v@example.com", first_name="Vee")
    waiting = asked(victim)
    html = boss.get(f"{PAGE}?confirm={waiting.pk}").content.decode()
    assert "Delete this account?" in html and "Vee, v@example.com" in html
    assert "Note down the places to clean first" in html and "cannot be undone" in html
    assert User.objects.filter(pk=victim.pk).exists()
    assert boss.get(f"{PAGE}?confirm=9999").status_code == 404


def test_the_confirmation_warns_when_the_email_names_an_admin(boss, settings, db):
    settings.VOLKIT_ADMIN_EMAILS = ["v@example.com"]
    waiting = asked(User.objects.create_user("v@example.com", "v@example.com"))
    assert "become an admin again" in boss.get(f"{PAGE}?confirm={waiting.pk}").content.decode()
    settings.VOLKIT_ADMIN_EMAILS = []
    assert "become an admin again" not in boss.get(f"{PAGE}?confirm={waiting.pk}").content.decode()


# --- carrying it out ---------------------------------------------------------

def test_a_deletion_removes_the_account_and_its_finished_work(boss, db, caplog):
    victim = User.objects.create_user("v@example.com", "v@example.com", first_name="Vee")
    Identity.objects.create(user=victim, issuer="https://lt.example", sub="1")
    waiting = asked(victim)
    caplog.set_level(logging.DEBUG)
    got = delete(boss, waiting)
    assert "The account was deleted." in got.content.decode()
    assert not User.objects.filter(pk=victim.pk).exists()
    assert not (TaskClaim.objects.exists() or BoardClaim.objects.exists() or DeletionRequest.objects.exists())
    assert "v@example.com" not in caplog.text and "Vee" not in caplog.text


def test_it_leaves_one_history_entry_that_names_no_one(boss, root, db):
    victim = User.objects.create_user("v@example.com", "v@example.com", first_name="Vee")
    from django.contrib.contenttypes.models import ContentType
    LogEntry.objects.create(user=root, content_type=ContentType.objects.get_for_model(User), object_id=str(victim.pk),
                            object_repr="v@example.com", action_flag=2, change_message="changed v@example.com")
    waiting = asked(victim)
    delete(boss, waiting)
    entry = LogEntry.objects.filter(action_flag=DELETION).get()
    assert entry.user_id == root.pk and entry.object_repr == "a deleted account" and entry.action_time
    history = " ".join(f"{e.object_repr} {e.change_message}" for e in LogEntry.objects.all())
    assert "v@example.com" not in history and "Vee" not in history


def test_another_persons_account_and_request_are_left_alone(boss, db):
    victim = User.objects.create_user("v@example.com", "v@example.com")
    bystander = User.objects.create_user("b@example.com", "b@example.com")
    delete(boss, asked(victim))
    keep = asked(bystander)
    assert User.objects.filter(pk=bystander.pk).exists() and DeletionRequest.objects.filter(pk=keep.pk).exists()
    assert TaskClaim.objects.filter(user=bystander).exists()


def test_a_superusers_own_account_is_refused(boss, root):
    waiting = asked(root)
    got = delete(boss, waiting)
    assert "your own account" in got.content.decode()
    assert User.objects.filter(pk=root.pk).exists() and DeletionRequest.objects.filter(pk=waiting.pk).exists()
    assert "another superuser deletes it" in boss.get(PAGE).content.decode()


def test_another_superuser_may_delete_a_superusers_account(boss, db):
    other_root = User.objects.create_user("r2@example.com", "r2@example.com", is_staff=True, is_superuser=True)
    delete(boss, asked(other_root))
    assert not User.objects.filter(pk=other_root.pk).exists()


def test_a_request_that_is_gone_deletes_nothing(boss, db):
    victim = User.objects.create_user("v@example.com", "v@example.com")
    waiting = asked(victim)
    pk = waiting.pk
    waiting.delete()
    got = boss.post(PAGE, {"request_id": pk}, follow=True)
    assert "is gone" in got.content.decode() and User.objects.filter(pk=victim.pk).exists()
    assert boss.post(PAGE, {"request_id": "x"}).status_code == 400


def test_the_post_needs_the_csrf_token(root, db):
    victim = User.objects.create_user("v@example.com", "v@example.com")
    waiting = asked(victim)
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(root)
    assert strict.post(PAGE, {"request_id": waiting.pk}).status_code == 403
    assert User.objects.filter(pk=victim.pk).exists()


# --- withdrawing the public claims -------------------------------------------

def test_claims_come_down_before_the_account_goes(boss, lt, db):
    victim = User.objects.create_user("v@example.com", "v@example.com")
    delete(boss, asked(victim, withdraw=True, claims=["11", "12"]))
    assert lt.methods() == ["DELETE", "DELETE"]
    assert [u for _, u, *_ in lt.seen] == [f"{BASE}/api/claims/11", f"{BASE}/api/claims/12"]
    assert not User.objects.filter(pk=victim.pk).exists()


def test_a_person_who_did_not_choose_it_keeps_their_public_certificates(boss, lt, db):
    victim = User.objects.create_user("v@example.com", "v@example.com")
    delete(boss, asked(victim, withdraw=False, claims=["11"]))
    assert lt.seen == [] and not User.objects.filter(pk=victim.pk).exists()


def test_a_claim_that_is_already_gone_counts(boss, lt, db):
    lt.delete = Answer(404, {"success": False, "error": "Claim not found"})
    victim = User.objects.create_user("v@example.com", "v@example.com")
    delete(boss, asked(victim, withdraw=True, claims=["11"]))
    assert not User.objects.filter(pk=victim.pk).exists()


@pytest.mark.parametrize("answer, fail", [
    (Answer(403, {"success": False, "code": "DELETE_FORBIDDEN"}), None),
    (Answer(500, {}), None),
    (Answer(200, {}), TimeoutError("timed out")),
])
def test_a_refused_or_failed_withdrawal_stops_the_deletion(boss, lt, db, answer, fail):
    lt.delete, lt.fail = answer, fail
    victim = User.objects.create_user("v@example.com", "v@example.com")
    waiting = asked(victim, withdraw=True, claims=["11"])
    got = delete(boss, waiting)
    html = got.content.decode()
    assert "could not be withdrawn" in html and "Nothing was deleted" in html
    assert User.objects.filter(pk=victim.pk).exists() and DeletionRequest.objects.filter(pk=waiting.pk).exists()
    assert CertificateRequest.objects.get(user=victim).linkedtrust_claim_id == "11"
    assert TaskClaim.objects.filter(user=victim).exists()


def test_linkedtrust_not_set_up_with_claims_left_deletes_nothing(boss, lt, settings, db):
    settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = ""
    victim = User.objects.create_user("v@example.com", "v@example.com")
    got = delete(boss, asked(victim, withdraw=True, claims=["11"]))
    assert "LinkedTrust is not set up" in got.content.decode() and User.objects.filter(pk=victim.pk).exists()
    assert lt.seen == []


def test_a_retry_after_a_partial_withdrawal_carries_on(boss, lt, db):
    victim = User.objects.create_user("v@example.com", "v@example.com")
    waiting = asked(victim, withdraw=True, claims=["11", "12"])
    calls = []
    original = lt.open

    def second_fails_once(req, timeout=None):
        calls.append(req.full_url)
        if req.full_url.endswith("/12") and calls.count(req.full_url) == 1:
            lt.delete = Answer(500, {})
        else:
            lt.delete = Answer(200, {})
        return original(req, timeout)

    lt.open = second_fails_once
    delete(boss, waiting)
    assert User.objects.filter(pk=victim.pk).exists()
    assert sorted(CertificateRequest.objects.values_list("linkedtrust_claim_id", flat=True)) == ["", "12"]
    delete(boss, waiting)
    assert not User.objects.filter(pk=victim.pk).exists()
    # The first claim was not sent again.
    assert [u for u in calls if u.endswith("/11")] == [f"{BASE}/api/claims/11"]


def test_too_little_time_stops_and_says_to_press_again(boss, lt, monkeypatch, db):
    victim = User.objects.create_user("v@example.com", "v@example.com")
    waiting = asked(victim, withdraw=True, claims=["11", "12", "13"])
    ticks = iter([0, 0, 0, 100])   # start, first call fine, second fine, then no time left
    monkeypatch.setattr(deletions, "clock", lambda: next(ticks, 100))
    got = delete(boss, waiting)
    html = got.content.decode()
    assert "no time to withdraw the last 1 certificate" in html and "Press the button again" in html
    assert User.objects.filter(pk=victim.pk).exists()
    assert len(lt.seen) == 2
    monkeypatch.setattr(deletions, "clock", lambda: 0)
    delete(boss, waiting)
    assert not User.objects.filter(pk=victim.pk).exists() and len(lt.seen) == 3


def test_each_call_to_linkedtrust_is_held_to_the_time_that_is_left(boss, lt, monkeypatch, db):
    seen = []
    original = lt.open
    lt.open = lambda req, timeout=None: (seen.append(timeout), original(req, timeout))[1]
    monkeypatch.setattr(deletions, "clock", lambda: 0)
    victim = User.objects.create_user("v@example.com", "v@example.com")
    delete(boss, asked(victim, withdraw=True, claims=["11"]))
    assert seen == [linkedtrust.TIMEOUT] and seen[0] < 30


def test_no_network_call_is_made_inside_the_transaction(boss, lt, monkeypatch, db):
    from django.db import connection
    victim = User.objects.create_user("v@example.com", "v@example.com")
    waiting = asked(victim, withdraw=True, claims=["11"])
    # The test itself runs in a transaction; a transaction of the view's own is one more savepoint.
    outside = len(connection.savepoint_ids)
    inside = []
    original = lt.open
    lt.open = lambda req, timeout=None: (inside.append(len(connection.savepoint_ids)), original(req, timeout))[1]
    delete(boss, waiting)
    assert inside == [outside]


def test_a_request_cancelled_before_the_last_step_deletes_nothing(boss, lt, db):
    victim = User.objects.create_user("v@example.com", "v@example.com")
    waiting = asked(victim, withdraw=True, claims=["11"])
    original = lt.open

    def cancelled_meanwhile(req, timeout=None):
        DeletionRequest.objects.filter(pk=waiting.pk).delete()   # the person pressed Cancel
        return original(req, timeout)

    lt.open = cancelled_meanwhile
    got = delete(boss, waiting)
    assert "cancelled their request meanwhile" in got.content.decode()
    assert User.objects.filter(pk=victim.pk).exists() and TaskClaim.objects.filter(user=victim).exists()


# --- the strip on the home page ----------------------------------------------

def test_the_strip_counts_waiting_deletions_for_a_superuser_only(client, root, db):
    client.force_login(root)
    assert "account deletion" not in client.get("/").content.decode()
    asked(User.objects.create_user("a@example.com", "a@example.com"))
    asked(User.objects.create_user("b@example.com", "b@example.com"))
    html = client.get("/").content.decode()
    assert f'href="{PAGE}">2 account deletions waiting</a>' in html
    staff = finished_list(User.objects.create_user("st@example.com", "st@example.com", is_staff=True))
    client.force_login(staff)
    assert "account deletion" not in client.get("/").content.decode()
    volunteer = finished_list(User.objects.create_user("vo@example.com", "vo@example.com"))
    client.force_login(volunteer)
    assert "account deletion" not in client.get("/").content.decode()


# --- a certificate published while the account is being deleted -----------------

def publish_during_withdrawal(lt, user, claim_id="99"):
    """After the first claim comes down, a new one is published for the same person."""
    original = lt.open
    state = {"done": False}

    def open_then_publish(req, timeout=None):
        got = original(req, timeout)
        if not state["done"]:
            state["done"] = True
            cert = Certificate.objects.create(name="Late", slug="late")
            CertificateRequest.objects.create(user=user, certificate=cert, issued_at="2026-02-01T00:00:00Z",
                                              link=f"{BASE}/api/share/{claim_id}", linkedtrust_claim_id=claim_id)
        return got

    lt.open = open_then_publish


def test_a_claim_published_during_the_withdrawal_stops_the_deletion_and_the_next_press_takes_it_down(
        boss, lt, db):
    victim = User.objects.create_user("v@example.com", "v@example.com")
    waiting = asked(victim, withdraw=True, claims=["11"])
    publish_during_withdrawal(lt, victim)
    html = delete(boss, waiting).content.decode()
    assert "published meanwhile" in html and "Nothing was deleted" in html
    assert User.objects.filter(pk=victim.pk).exists()
    assert list(CertificateRequest.objects.exclude(linkedtrust_claim_id="")
                .values_list("linkedtrust_claim_id", flat=True)) == ["99"]
    delete(boss, waiting)
    assert [u for u in (s[1] for s in lt.seen)][-1] == f"{BASE}/api/claims/99"
    assert not User.objects.filter(pk=victim.pk).exists()


def test_without_the_choice_a_published_claim_does_not_stop_the_deletion(boss, lt, db):
    victim = User.objects.create_user("v@example.com", "v@example.com")
    waiting = asked(victim, withdraw=False, claims=["11"])
    delete(boss, waiting)
    assert lt.seen == [] and not User.objects.filter(pk=victim.pk).exists()


def test_a_cancel_after_a_partial_withdrawal_says_what_stays_down(boss, lt, db):
    victim = User.objects.create_user("v@example.com", "v@example.com")
    person = Client()
    person.force_login(victim)

    def cancelled():
        return person.post("/me/data/", {"action": "cancel"}, follow=True).content.decode()

    waiting = asked(victim, withdraw=True, claims=["11", "12"])
    lt.delete = Answer(500, {})
    delete(boss, waiting)
    assert "Nothing was deleted." in cancelled()  # neither came down
    waiting = DeletionRequest.objects.create(user=victim, withdraw_claims=True)
    CertificateRequest.objects.filter(linkedtrust_claim_id="11").update(linkedtrust_claim_id="")
    said = cancelled()
    assert "stay withdrawn" in said and "Nothing was deleted." not in said
    assert not DeletionRequest.objects.exists()
