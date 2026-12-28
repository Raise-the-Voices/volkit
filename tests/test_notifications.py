"""The bell: what is new for the signed-in person, worked out on each read."""

from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from conftest import EMBED
from dashboard.models import (BoardClaim, Certificate, CertificateRequest, Event, OnboardingState,
                              PointsRule, Task, TaskClaim)

LIST = "/api/me/notifications/"
SEEN = "/api/me/notifications/seen/"
MINUTE = timedelta(minutes=1)


def ago(**kw):
    return timezone.now() - timedelta(**kw)


def entries(client):
    return client.get(LIST).json()["entries"]


def kinds(client):
    return [e["kind"] for e in entries(client)]


@pytest.fixture
def cert(db):
    return Certificate.objects.create(name="Thank You", slug="thank-you", tasks_required=1)


def issued(user, cert, when, link="https://certs.example/1"):
    return CertificateRequest.objects.create(user=user, certificate=cert, issued_at=when, link=link)


def claimed(user, days_ago, task=None, **over):
    task = task or Task.objects.create(title="Call", description="Call them", **over)
    claim = TaskClaim.objects.create(user=user, task=task)
    TaskClaim.objects.filter(pk=claim.pk).update(created_at=timezone.now() - days_ago)
    return claim


def test_signed_out_is_refused(client, db):
    assert client.get(LIST).status_code in (401, 403)
    assert client.post(SEEN, **EMBED).status_code in (401, 403)


def test_a_person_with_nothing_new_has_an_empty_list(client, person):
    client.force_login(person)
    assert client.get(LIST).json() == {"unread": 0, "entries": []}


# --- certificates ---

def test_an_issued_certificate_is_news_for_thirty_days(client, person, cert):
    row = issued(person, cert, ago(days=30) + MINUTE)
    client.force_login(person)
    [e] = entries(client)
    assert e["kind"] == "certificate-issued"
    assert e["id"] == f"certificate-issued-{row.pk}"
    assert e["title"] == "Your certificate was issued: Thank You"
    assert e["url"] == "https://certs.example/1"
    assert e["due"] is None
    CertificateRequest.objects.filter(pk=row.pk).update(issued_at=ago(days=30) - MINUTE)
    assert kinds(client) == []


def test_a_rejected_request_says_why_for_thirty_days(client, person, cert):
    row = CertificateRequest.objects.create(
        user=person, certificate=cert, rejected_at=ago(days=30) + MINUTE, reject_reason="Not done yet.")
    client.force_login(person)
    [e] = entries(client)
    assert (e["kind"], e["detail"], e["url"]) == ("certificate-rejected", "Not done yet.", "http://testserver/")
    CertificateRequest.objects.filter(pk=row.pk).update(rejected_at=ago(days=30) - MINUTE)
    assert kinds(client) == []


def test_an_open_request_is_not_news(client, person, cert):
    CertificateRequest.objects.create(user=person, certificate=cert)
    client.force_login(person)
    assert kinds(client) == []


# --- claims ---

def test_a_claim_on_its_last_day_is_news_a_day_earlier_is_not(client, person):
    PointsRule.objects.update_or_create(pk=1, defaults={"claim_days": 5})
    claimed(person, timedelta(days=4) - MINUTE)
    client.force_login(person)
    assert kinds(client) == []
    TaskClaim.objects.update(created_at=ago(days=4, minutes=1))
    [e] = entries(client)
    assert e["kind"] == "claim-ending"
    assert e["title"] == "Last day to finish: Call"
    claim = TaskClaim.objects.get()
    assert parse_datetime(e["due"]) == claim.created_at + timedelta(days=5)
    assert e["url"] == f"http://testserver/tasks/{claim.task_id}/"


def test_a_claim_that_has_run_out_is_not_news_and_is_not_let_go_by_reading(client, person):
    claimed(person, timedelta(days=5) + MINUTE)
    client.force_login(person)
    assert kinds(client) == []
    assert TaskClaim.objects.count() == 1


def test_a_finished_claim_is_not_news(client, person):
    claim = claimed(person, timedelta(days=4, hours=12))
    TaskClaim.objects.filter(pk=claim.pk).update(completed_at=timezone.now(), points=1)
    client.force_login(person)
    assert kinds(client) == []


def test_a_task_s_own_days_decide(client, person):
    claimed(person, timedelta(days=2, hours=12), claim_days=3)
    client.force_login(person)
    assert kinds(client) == ["claim-ending"]


def test_a_claim_of_a_task_that_is_off_is_not_news(client, person):
    claimed(person, timedelta(days=4, hours=12), active=False)
    client.force_login(person)
    assert kinds(client) == []


def test_a_board_claim_on_its_last_day_is_news(client, person):
    claim = BoardClaim.objects.create(user=person, item="board:sudan:task:4", title="Write to the clinic")
    client.force_login(person)
    assert kinds(client) == []
    BoardClaim.objects.filter(pk=claim.pk).update(claimed_at=ago(days=4, hours=12))
    [e] = entries(client)
    assert parse_datetime(e["due"]) == BoardClaim.objects.get().claimed_at + timedelta(days=5)
    assert (e["kind"], e["title"], e["url"]) == (
        "board-claim-ending", "Last day to finish: Write to the clinic", "http://testserver/")
    BoardClaim.objects.filter(pk=claim.pk).update(claimed_at=ago(days=5) - MINUTE)
    assert kinds(client) == []
    BoardClaim.objects.filter(pk=claim.pk).update(claimed_at=ago(days=4, hours=12), done_at=timezone.now(), points=1)
    assert kinds(client) == []


# --- events ---

def test_an_event_in_the_next_day_is_news_for_everyone(client, person, other):
    Event.objects.create(title="Briefing", starts_at=timezone.now() + timedelta(hours=23, minutes=59),
                         url="https://events.example/b")
    for who in (person, other):
        client.force_login(who)
        [e] = entries(client)
        assert (e["kind"], e["title"], e["url"]) == ("event-soon", "Starting soon: Briefing", "https://events.example/b")
        assert parse_datetime(e["due"]) == Event.objects.get().starts_at


def test_an_event_past_the_limits_is_not_news(client, person):
    Event.objects.create(title="Later", starts_at=timezone.now() + timedelta(hours=24, minutes=1))
    Event.objects.create(title="Started", starts_at=timezone.now() - MINUTE)
    Event.objects.create(title="Off", starts_at=timezone.now() + timedelta(hours=2), active=False)
    client.force_login(person)
    assert kinds(client) == []


def test_an_event_without_a_link_goes_to_the_dashboard(client, person):
    Event.objects.create(title="Briefing", starts_at=timezone.now() + timedelta(hours=2))
    client.force_login(person)
    assert entries(client)[0]["url"] == "http://testserver/"


# --- whose ---

def test_another_person_s_rows_are_never_shown(client, person, other, cert):
    issued(other, cert, ago(days=1))
    claimed(other, timedelta(days=4, hours=12))
    BoardClaim.objects.create(user=other, item="board:s:task:1", title="x")
    BoardClaim.objects.update(claimed_at=ago(days=4, hours=12))
    client.force_login(person)
    assert client.get(LIST).json() == {"unread": 0, "entries": []}


# --- unread, seen, the limit ---

def test_unread_is_later_than_the_last_time_the_bell_was_opened(client, person, cert):
    issued(person, cert, ago(days=2))
    client.force_login(person)
    body = client.get(LIST).json()
    assert body["unread"] == 1 and body["entries"][0]["unread"] is True
    assert client.post(SEEN, **EMBED).json() == {"unread": 0}
    body = client.get(LIST).json()
    assert body["unread"] == 0 and body["entries"][0]["unread"] is False
    second = Certificate.objects.create(name="Second", slug="second", tasks_required=1)
    issued(person, second, timezone.now(), link="https://certs.example/2")
    body = client.get(LIST).json()
    assert body["unread"] == 1
    assert [e["unread"] for e in body["entries"]] == [True, False]


def test_seen_writes_only_its_own_field(client, person):
    OnboardingState.objects.create(user=person)
    before = OnboardingState.objects.get().updated_at
    client.force_login(person)
    client.post(SEEN, **EMBED)
    row = OnboardingState.objects.get()
    assert row.notifications_seen_at is not None
    assert row.updated_at == before


def test_seen_makes_the_row_when_there_is_none(client, person):
    client.force_login(person)
    client.post(SEEN, **EMBED)
    assert OnboardingState.objects.get(user=person).notifications_seen_at is not None


def test_reading_writes_nothing(client, person, cert):
    issued(person, cert, ago(days=2))
    OnboardingState.objects.create(user=person)
    before = OnboardingState.objects.values().get()
    client.force_login(person)
    client.get(LIST)
    assert OnboardingState.objects.values().get() == before


def test_reading_without_a_row_makes_none(client, person, cert):
    issued(person, cert, ago(days=2))
    client.force_login(person)
    client.get(LIST)
    assert not OnboardingState.objects.exists()


def test_newest_first_and_at_most_twenty(client, person, cert):
    for n in range(25):
        Event.objects.create(title=f"E{n}", starts_at=timezone.now() + timedelta(hours=1, minutes=n))
    client.force_login(person)
    body = client.get(LIST).json()
    assert len(body["entries"]) == 20 and body["unread"] == 20
    ats = [e["at"] for e in body["entries"]]
    assert ats == sorted(ats, reverse=True)
    assert len({e["id"] for e in body["entries"]}) == 20


def test_the_nav_carries_the_same_count(client, person, cert):
    issued(person, cert, ago(days=2))
    client.force_login(person)
    assert client.get("/api/nav/").json()["me"]["unread"] == 1
    client.post(SEEN, **EMBED)
    assert client.get("/api/nav/").json()["me"]["unread"] == 0


def test_signed_out_nav_has_no_count(client, db):
    assert client.get("/api/nav/").json()["me"] is None


def test_the_number_of_queries_does_not_grow_with_the_rows(client, person, cert):
    client.force_login(person)

    def count():
        with CaptureQueriesContext(connection) as q:
            client.get(LIST)
        return len(q)

    few = count()
    for n in range(4):
        other_cert = Certificate.objects.create(name=f"C{n}", slug=f"c{n}", tasks_required=1)
        issued(person, other_cert, ago(days=1))
        claimed(person, timedelta(days=4, hours=12))
        BoardClaim.objects.create(user=person, item=f"board:s:task:{n}", title="t")
        Event.objects.create(title=f"E{n}", starts_at=timezone.now() + timedelta(hours=2))
    BoardClaim.objects.update(claimed_at=ago(days=4, hours=12))
    assert len(entries(client)) == 16
    assert count() == few


def test_an_event_added_after_the_bell_was_opened_is_unread_even_in_its_last_day(client, person):
    client.force_login(person)
    client.post(SEEN, **EMBED)
    Event.objects.create(title="Briefing", starts_at=timezone.now() + timedelta(hours=10))
    body = client.get(LIST).json()
    assert body["unread"] == 1 and body["entries"][0]["unread"] is True


def test_an_event_changed_inside_its_last_day_is_unread_again(client, person):
    event = Event.objects.create(title="Briefing", starts_at=timezone.now() + timedelta(hours=10))
    client.force_login(person)
    client.post(SEEN, **EMBED)
    assert client.get(LIST).json()["unread"] == 0
    event.title = "Briefing, new room"
    event.save()
    assert client.get(LIST).json()["unread"] == 1


def test_an_event_last_changed_days_ago_became_news_24_hours_before_it_starts(client, person):
    event = Event.objects.create(title="Briefing", starts_at=timezone.now() + timedelta(hours=10))
    Event.objects.filter(pk=event.pk).update(updated_at=ago(days=3))
    client.force_login(person)
    [e] = entries(client)
    assert parse_datetime(e["at"]) == event.starts_at - timedelta(days=1)
