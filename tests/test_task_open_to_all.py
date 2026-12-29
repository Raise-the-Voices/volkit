"""A task with as many places as a task can have is open to everyone: the server
says so, and the row and the page leave the count of places out."""

from datetime import timedelta

import pytest
from django.utils import timezone

from dashboard import event_steps, tasks
from dashboard.models import CAPACITY_MAX, Event, Task
from sources import next_js


def row(client, task):
    return next(t for t in client.get("/api/tasks/").json()["tasks"] if t["id"] == f"local:{task.id}")


@pytest.mark.django_db
def test_the_rule_is_the_model_s_own_limit():
    assert tasks.open_to_all(Task(capacity=CAPACITY_MAX)) is True
    assert tasks.open_to_all(Task(capacity=CAPACITY_MAX - 1)) is False
    assert tasks.open_to_all(Task(capacity=1)) is False


@pytest.mark.django_db
def test_an_event_s_steps_are_open_to_everyone(client, person):
    event = Event.objects.create(title="Evidence workshop", url="https://raisethevoices.org/e",
                                 starts_at=timezone.now() + timedelta(days=5))
    steps, _ = event_steps.create_event_steps(event)
    client.force_login(person)
    said = row(client, steps[0])
    assert said["open_to_all"] is True
    # The fields that were there say what they said.
    assert (said["capacity"], said["taken"], said["full"]) == (CAPACITY_MAX, 0, False)
    assert 'data-open-to-all="1"' in client.get(f"/tasks/{steps[0].id}/").content.decode()


@pytest.mark.django_db
def test_a_task_of_a_few_places_is_not(client, person):
    task = Task.objects.create(title="t", description="d", capacity=5)
    client.force_login(person)
    assert row(client, task)["open_to_all"] is False
    assert client.get(f"/api/tasks/{task.id}/").json()["open_to_all"] is False
    html = client.get(f"/tasks/{task.id}/").content.decode()
    assert 'data-open-to-all="0"' in html and 'data-capacity="5"' in html


def test_the_scripts_hold_no_number_for_it():
    """The flag is the server's; neither script compares a capacity with a number."""
    for name, source in (("next.js", next_js()), ("task.js", open("dashboard/static/task.js").read())):
        assert str(CAPACITY_MAX) not in source, name
