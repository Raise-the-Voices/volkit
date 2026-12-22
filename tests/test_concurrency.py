"""Two people at the same moment, on a database that has row locks.

SQLite ignores `select_for_update`, so these run on Postgres only (CI runs the suite on both).
Each thread is a request of its own, on a connection of its own. Run with `pytest -m concurrency`."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.test import Client
from django.utils import timezone

from conftest import EMBED
from dashboard.models import Event, Task, TaskClaim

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
