"""The Task list in the admin: a step's place edited in the row never reaches
the database as a duplicate, and an ordinary task is edited as before."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from dashboard import event_steps
from dashboard.models import Event, Task

LIST = "/admin/dashboard/task/"
MESSAGE = "This event already has a step in that place."


@pytest.fixture
def boss(client, db):
    user = get_user_model().objects.create_superuser("root@example.com", "root@example.com", "x")
    client.force_login(user)
    return user


def make_event(**over):
    over.setdefault("title", "Evidence workshop")
    return Event.objects.create(starts_at=timezone.now() + timedelta(days=5), **over)


def rows(client, tasks, **orders):
    """Post the list's formset: each task with the order given (or its own)."""
    data = {"form-TOTAL_FORMS": len(tasks), "form-INITIAL_FORMS": len(tasks),
            "form-MIN_NUM_FORMS": 0, "form-MAX_NUM_FORMS": 1000, "_save": "Save"}
    for i, task in enumerate(tasks):
        data[f"form-{i}-id"] = task.pk
        data[f"form-{i}-order"] = orders.get(f"t{task.pk}", task.order)
        if task.active:
            data[f"form-{i}-active"] = "on"
    return client.post(LIST, data)


def orders_of(event):
    return list(Task.objects.filter(event=event).order_by("order").values_list("order", flat=True))


@pytest.mark.django_db
def test_a_step_given_a_place_another_step_holds_is_a_form_error(client, boss):
    event = make_event()
    steps, _ = event_steps.create_event_steps(event)
    got = rows(client, steps, **{f"t{steps[1].pk}": 1})
    assert got.status_code == 200
    assert MESSAGE in got.content.decode()
    assert orders_of(event) == [1, 2, 3, 4]


@pytest.mark.django_db
def test_two_steps_given_the_same_new_place_are_refused_and_nothing_is_saved(client, boss):
    event = make_event()
    steps, _ = event_steps.create_event_steps(event)
    got = rows(client, steps, **{f"t{steps[0].pk}": 7, f"t{steps[1].pk}": 7})
    assert got.status_code == 200
    assert "cannot take the same place" in got.content.decode()
    assert orders_of(event) == [1, 2, 3, 4]


@pytest.mark.django_db
def test_a_step_may_take_a_free_place_in_the_list(client, boss):
    event = make_event()
    steps, _ = event_steps.create_event_steps(event)
    got = rows(client, steps, **{f"t{steps[3].pk}": 9})
    assert got.status_code == 302
    assert orders_of(event) == [1, 2, 3, 9]


@pytest.mark.django_db
def test_an_ordinary_task_is_edited_in_the_list_as_before(client, boss):
    due = timezone.localdate() + timedelta(days=3)
    one = Task.objects.create(title="a", description="d", tags=["x"], order=1, due_on=due)
    two = Task.objects.create(title="b", description="d", tags=["x"], order=1, due_on=due)
    got = rows(client, [one, two], **{f"t{two.pk}": 5})
    assert got.status_code == 302
    two.refresh_from_db()
    assert two.order == 5
    got = rows(client, [one, two], **{f"t{one.pk}": 5})   # a plain task may share a place
    assert got.status_code == 302


@pytest.mark.django_db
def test_the_add_form_refuses_a_place_the_event_already_has(client, boss):
    event = make_event()
    event_steps.create_event_steps(event)
    got = client.post(LIST + "add/", {
        "title": "t", "description": "d", "team": "", "tags": '["x"]', "minutes": 30,
        "capacity": 1, "order": 1, "active": "on", "url": "", "event": event.pk,
        "due_on": (timezone.localdate() + timedelta(days=3)).isoformat()})
    assert got.status_code == 200 and MESSAGE in got.content.decode()
    assert Task.objects.filter(event=event).count() == 4
