"""The number of people who can take a task: its limits, and its floor."""

import pytest
from django.core.exceptions import ValidationError

from dashboard.models import CAPACITY_MAX, CAPACITY_MIN, Task, TaskClaim, check_capacity


def a_task(**over):
    fields = {"title": "Write the report", "description": "It is short.", "tags": ["a"]}
    fields.update(over)
    return Task(**fields)


def test_a_task_holds_one_person_unless_it_says_more(db):
    assert Task.objects.create(title="A", description="B").capacity == 1


@pytest.mark.parametrize("value", [0, CAPACITY_MAX + 1])
def test_a_capacity_outside_the_limits_is_refused(value):
    with pytest.raises(ValidationError) as error:
        a_task(capacity=value).full_clean()
    assert "capacity" in error.value.message_dict


@pytest.mark.parametrize("value", [CAPACITY_MIN, CAPACITY_MAX])
def test_a_capacity_at_the_limits_is_fine(value):
    a_task(capacity=value).full_clean()


def test_the_capacity_cannot_go_below_the_people_who_hold_the_task(db, person, other):
    task = Task.objects.create(title="A", description="B", tags=["a"], capacity=3)
    TaskClaim.objects.create(user=person, task=task)
    TaskClaim.objects.create(user=other, task=task)
    task.capacity = 1
    with pytest.raises(ValidationError) as error:
        task.full_clean()
    assert error.value.message_dict["capacity"] == ["2 people already hold this task."]
    task.capacity = 2
    task.full_clean()


def test_one_holder_is_said_in_the_singular(db, person):
    task = Task.objects.create(title="A", description="B", tags=["a"], capacity=2)
    TaskClaim.objects.create(user=person, task=task)
    with pytest.raises(ValidationError) as error:
        check_capacity(task, 0)
    assert error.value.messages == ["1 person already holds this task."]


def test_the_admin_refuses_a_capacity_below_the_claims(client, db, person, other):
    from django.contrib.auth import get_user_model
    boss = get_user_model().objects.create_superuser("root", "root@example.com", "x")
    client.force_login(boss)
    task = Task.objects.create(title="A", description="B", tags=["a"], capacity=3)
    TaskClaim.objects.create(user=person, task=task)
    TaskClaim.objects.create(user=other, task=task)
    url = f"/admin/dashboard/task/{task.id}/change/"
    form = {"title": "A", "description": "B", "team": "", "tags": "[\"a\"]", "minutes": 30,
            "capacity": 1, "points": 1, "order": 0, "active": "on", "url": "",
            "due_on": "2099-01-01"}
    refused = client.post(url, form)
    assert refused.status_code == 200
    assert "2 people already hold this task." in refused.content.decode()
    task.refresh_from_db()
    assert task.capacity == 3
    form["capacity"] = 2
    assert client.post(url, form).status_code == 302
    task.refresh_from_db()
    assert task.capacity == 2
