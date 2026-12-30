"""What the task list reads to answer: the rows it shows, and not the past's."""

from datetime import timedelta
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from dashboard import event_steps, tasks
from dashboard.models import Event, Task, TaskClaim


def steps_of_an_event(days):
    event = Event.objects.create(title="Evidence workshop", speaker="Leyla A.",
                                 starts_at=timezone.now() + timedelta(days=days),
                                 url="https://raisethevoices.org/events/evidence")
    return event_steps.create_event_steps(event)[0]


def listed(client):
    return {int(t["id"].split(":")[1]) for t in client.get("/api/tasks/").json()["tasks"]}


@pytest.mark.django_db
def test_a_past_event_s_steps_and_their_claims_are_not_read(client, person, other):
    past, today = steps_of_an_event(-3)[0], steps_of_an_event(0)[0]
    crowd = get_user_model().objects.bulk_create([get_user_model()(username=f"v{n}") for n in range(20)])
    TaskClaim.objects.bulk_create([TaskClaim(user=user, task=past) for user in crowd])
    client.force_login(person)
    with mock.patch.object(tasks, "holders_of", wraps=tasks.holders_of) as asked:
        shown = listed(client)
    assert today.id in shown and past.id not in shown
    assert past.id not in {task.id for task in asked.call_args[0][0]}

    TaskClaim.objects.create(user=other, task=past)
    client.force_login(other)
    assert past.id in listed(client)
    client.force_login(person)
    assert past.id not in listed(client)


@pytest.mark.django_db
def test_a_task_s_claims_are_read_through_once_a_row(client, person):
    for n in range(3):
        Task.objects.create(title=f"Task {n}", description="d", capacity=5)
    client.force_login(person)
    with mock.patch.object(tasks, "standing", wraps=tasks.standing) as asked:
        assert len(listed(client)) == 3
    assert asked.call_count == 3
