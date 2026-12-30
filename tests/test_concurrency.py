"""Two people at the same moment, on a database that has row locks.

SQLite ignores `select_for_update`, so these run on Postgres only (CI runs the suite on both).
Each thread is a request of its own, on a connection of its own. Run with `pytest -m concurrency`."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from django.contrib.auth import get_user_model
from django.db import connection, connections, transaction
from django.test import Client, override_settings
from django.utils import timezone

from conftest import EMBED
from dashboard.event_steps import create_event_steps
from dashboard.models import BoardClaim, CompanyAsk, Event, OnboardingState, ShareablePost, Task, TaskClaim
from dashboard.onboarding import onboarding_list

pytestmark = [
    pytest.mark.skipif(connection.vendor != "postgresql", reason="needs row locks"),
    pytest.mark.django_db(transaction=True),
    pytest.mark.concurrency,
]
PEOPLE = 8


def at_once(users, *urls):
    """Each person posts at the same moment, to the urls in turn; the statuses, sorted."""
    clients = []
    for user in users:
        client = Client()
        client.force_login(user)
        clients.append(client)
    ready = Barrier(len(clients))

    def press(client, url):
        try:
            ready.wait(timeout=10)
            return client.post(url, **EMBED).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(len(clients)) as pool:
        return sorted(pool.map(press, clients, [urls[i % len(urls)] for i in range(len(clients))]))


def people(n, **fields):
    return [get_user_model().objects.create_user(f"racer-{i}", **fields) for i in range(n)]


@pytest.mark.parametrize("capacity", [1, 3])
def test_a_task_never_takes_more_people_than_its_places(capacity):
    task = Task.objects.create(title="t", description="d", capacity=capacity)
    got = at_once(people(PEOPLE), f"/api/tasks/{task.id}/claim/")
    assert got == [200] * capacity + [409] * (PEOPLE - capacity)
    assert TaskClaim.objects.filter(task=task).count() == capacity


def test_two_editors_make_an_events_steps_once():
    event = Event.objects.create(title="e", starts_at=timezone.now() + timedelta(days=5),
                                 url="https://x.example/e")
    got = at_once(people(4, is_staff=True), f"/api/events/{event.id}/steps/")
    assert got == [200, 200, 200, 201]
    assert Task.objects.filter(event=event).count() == 5


@pytest.mark.claim_limits
def test_one_person_pressing_two_tasks_at_once_takes_one():
    urls = [f"/api/tasks/{Task.objects.create(title=t, description='d').id}/claim/" for t in ("a", "b")]
    person = people(1)[0]
    assert at_once([person, person], *urls) == [200, 429]


def while_writing(row, change, user, method, url, *body):
    """The status of a request that arrives while a change to the row is written and not committed yet.

    The change is the row's new values, or a function that writes what it wants."""
    client = Client()
    client.force_login(user)

    def send():
        try:
            kind = {"content_type": "application/json"} if body else {}
            return getattr(client, method)(url, *body, **kind, **EMBED).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(1) as pool:
        with transaction.atomic():
            type(row).objects.select_for_update().get(pk=row.pk)
            if callable(change):
                change()
            else:
                type(row).objects.filter(pk=row.pk).update(**change)
            answer = pool.submit(send)
            time.sleep(1)   # long enough for the request to reach the row and wait for it
            assert not answer.done()
        return answer.result(timeout=10)


def test_letting_go_never_erases_a_finish_of_the_same_moment():
    person = people(1)[0]
    task = Task.objects.create(title="t", description="d")
    claim = TaskClaim.objects.create(user=person, task=task)
    got = while_writing(claim, {"completed_at": timezone.now(), "points": 1},
                        person, "delete", f"/api/tasks/{task.id}/claim/")
    assert got == 409 and TaskClaim.objects.get(pk=claim.pk).points == 1


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example", VOLKIT_TASK_BOARD_PROJECT="sudan")
def test_letting_go_of_a_board_item_never_erases_a_finish_of_the_same_moment():
    person = people(1)[0]
    claim = BoardClaim.objects.create(user=person, item="board:sudan:task:4", title="t")
    got = while_writing(claim, {"done_at": timezone.now(), "points": 1},
                        person, "delete", f"/api/board-claims/{claim.pk}/")
    assert got == 409 and BoardClaim.objects.get(pk=claim.pk).points == 1


def test_a_step_ticked_at_the_same_moment_as_another_is_not_lost():
    person = people(1)[0]
    first, second = [s["id"] for s in onboarding_list()[0]][:2]
    state = OnboardingState.objects.create(user=person)
    got = while_writing(state, {"done": [first], "ticked_at": {first: "2026-01-01T00:00:00+00:00"}},
                        person, "post", "/api/me/onboarding/", {"step": second, "done": True})
    state.refresh_from_db()
    assert got == 200 and state.done == [first, second] and set(state.ticked_at) == {first, second}


def a_row(kind):
    """A row an editor changes: itself, its address and what the form sends."""
    if kind == "task":
        row = Task.objects.create(title="t", description="d")
        return row, f"/api/tasks/{row.pk}/", {"title": "New", "description": "d",
                                             "due_on": timezone.localdate().isoformat()}
    if kind == "event":
        row = Event.objects.create(title="e", starts_at=timezone.now() + timedelta(days=5))
        return row, f"/api/events/{row.pk}/", {"title": "New", "starts_at": row.starts_at.isoformat()}
    if kind == "ask":
        row = CompanyAsk.objects.create(company="c", quote="q")
        return row, f"/api/asks/{row.pk}/", {"company": "New", "quote": "q"}
    row = ShareablePost.objects.create(author="a", summary="s")
    return row, f"/api/amplify/{row.pk}/", {"author": "New", "summary": "s"}


@pytest.mark.parametrize("kind", ["task", "event", "ask", "post"])
def test_a_save_never_brings_back_what_was_archived_at_the_same_moment(kind):
    row, url, body = a_row(kind)
    got = while_writing(row, {"active": False}, people(1, is_staff=True)[0], "put", url, body)
    row.refresh_from_db()
    assert got == 200 and row.active is False


@pytest.mark.parametrize("kind", ["task", "event", "ask", "post"])
def test_a_save_never_brings_back_what_was_deleted_at_the_same_moment(kind):
    row, url, body = a_row(kind)
    rows = type(row).objects.filter(pk=row.pk)
    assert while_writing(row, rows.delete, people(1, is_staff=True)[0], "put", url, body) == 404
    assert not rows.exists()


def test_the_places_never_go_below_a_claim_of_the_same_moment():
    editor, *holders = [*people(1, is_staff=True), *(get_user_model().objects.create_user(n) for n in "ab")]
    row, url, body = a_row("task")
    Task.objects.filter(pk=row.pk).update(capacity=2)
    got = while_writing(row, lambda: [TaskClaim.objects.create(user=u, task=row) for u in holders],
                        editor, "put", url, {**body, "capacity": 1})
    row.refresh_from_db()
    assert got == 400 and row.capacity == 2


def test_an_event_deleted_while_its_steps_are_made_takes_them_off():
    row, url, _ = a_row("event")
    got = while_writing(row, lambda: create_event_steps(row), people(1, is_staff=True)[0], "delete", url)
    assert got == 204 and not Event.objects.exists()
    assert set(Task.objects.values_list("active", "event")) == {(False, None)}
