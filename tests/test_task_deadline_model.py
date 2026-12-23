"""The deadline of a task: required when it is written, never in the past, and
left alone when an old task is saved again with the date it has."""

import datetime

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone

from dashboard.models import Task, check_due_on


def today():
    return timezone.localdate()


def days(n):
    return today() + datetime.timedelta(days=n)


def test_no_date_is_refused():
    with pytest.raises(ValidationError) as error:
        check_due_on(None, None)
    assert error.value.messages == ["Choose a deadline."]


def test_a_past_date_is_refused_for_a_new_task():
    with pytest.raises(ValidationError) as error:
        check_due_on(None, days(-1))
    assert error.value.messages == ["The deadline can't be in the past."]


def test_today_and_later_are_fine():
    check_due_on(None, today())
    check_due_on(None, days(30))


def test_a_task_keeps_its_old_date_but_cannot_move_to_another_past_one(db):
    task = Task.objects.create(title="A", description="B", tags=["a"], due_on=days(-10))
    check_due_on(task, days(-10))
    with pytest.raises(ValidationError):
        check_due_on(task, days(-9))
    check_due_on(task, days(1))


def test_a_task_with_no_date_cannot_be_saved_in_the_past(db):
    task = Task.objects.create(title="A", description="B", tags=["a"])
    with pytest.raises(ValidationError):
        check_due_on(task, days(-1))


# --- The admin form. -------------------------------------------------------

def form(**over):
    data = {"title": "A", "description": "B", "team": "", "tags": '["a"]', "minutes": 30,
            "capacity": 1, "points": 1, "order": 0, "active": "on", "url": ""}
    data.update(over)
    return data


@pytest.fixture
def boss(client, db):
    user = get_user_model().objects.create_superuser("root", "root@example.com", "x")
    client.force_login(user)
    return user


def test_the_admin_add_form_requires_a_date(client, boss):
    refused = client.post("/admin/dashboard/task/add/", form())
    assert refused.status_code == 200
    assert "Choose a deadline." in refused.content.decode()
    assert not Task.objects.exists()


def test_the_admin_refuses_a_past_date_and_takes_a_future_one(client, boss):
    past = client.post("/admin/dashboard/task/add/", form(due_on=days(-1).isoformat()))
    assert "The deadline can&#x27;t be in the past." in past.content.decode() or \
        "The deadline can't be in the past." in past.content.decode()
    assert client.post("/admin/dashboard/task/add/", form(due_on=days(5).isoformat())).status_code == 302
    assert Task.objects.get().due_on == days(5)


def test_an_old_task_without_a_date_asks_for_one_in_the_admin(client, boss):
    task = Task.objects.create(title="A", description="B", tags=["a"])
    url = f"/admin/dashboard/task/{task.id}/change/"
    assert "Choose a deadline." in client.post(url, form()).content.decode()
    assert client.post(url, form(due_on=days(3).isoformat())).status_code == 302
    task.refresh_from_db()
    assert task.due_on == days(3)


def test_the_admin_lets_an_old_date_stay(client, boss):
    task = Task.objects.create(title="A", description="B", tags=["a"], due_on=days(-10))
    url = f"/admin/dashboard/task/{task.id}/change/"
    assert client.post(url, form(due_on=days(-10).isoformat(), title="Renamed")).status_code == 302
    task.refresh_from_db()
    assert (task.title, task.due_on) == ("Renamed", days(-10))
    assert client.post(url, form(due_on=days(-9).isoformat())).status_code == 200
