"""The editor sets a task's points where the capacity is set: the API and the admin."""

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from conftest import EMBED
from dashboard.models import Task, TaskClaim
from test_tasks import body

LIST = "/api/tasks/"
JSON = {"content_type": "application/json", **EMBED}


def a_task(title="Write the report", **over):
    return Task.objects.create(title=title, description="It is short.", **over)


@pytest.mark.parametrize("value", [0, -1, 101, 1.5, "many"])
def test_the_api_refuses_points_outside_the_limits(client, editor, value):
    client.force_login(editor)
    got = client.post(LIST, body(points=value), **JSON)
    assert got.status_code == 400
    assert "points" in got.json()
    assert Task.objects.count() == 0


def test_an_editor_sets_the_points_when_a_task_is_written(client, editor):
    client.force_login(editor)
    got = client.post(LIST, body(points=7), **JSON)
    assert got.status_code == 201
    assert got.json()["points"] == 7
    assert Task.objects.get().points == 7


def test_a_task_written_without_points_is_worth_one(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(), **JSON).json()["points"] == 1


def test_an_editor_changes_the_points_of_a_task(client, editor):
    task = a_task(due_on="2099-01-01")
    client.force_login(editor)
    got = client.put(LIST + f"{task.id}/", body(points=40), **JSON)
    assert got.status_code == 200 and got.json()["points"] == 40
    task.refresh_from_db()
    assert task.points == 40


def test_a_save_that_names_no_points_keeps_them(client, editor):
    task = a_task(due_on="2099-01-01", points=9)
    client.force_login(editor)
    assert client.put(LIST + f"{task.id}/", body(), **JSON).status_code == 200
    task.refresh_from_db()
    assert task.points == 9


def test_the_list_and_the_task_carry_the_points(client, person):
    task = a_task(points=3)
    client.force_login(person)
    row = [r for r in client.get(LIST).json()["tasks"] if r["id"] == f"local:{task.id}"][0]
    assert row["points"] == 3
    assert client.get(LIST + f"{task.id}/").json()["points"] == 3


def test_the_list_does_not_ask_the_database_again_for_each_task(client, person):
    client.force_login(person)
    for n in range(3):
        a_task(title=f"Task {n}", points=n + 1)
    with CaptureQueriesContext(connection) as few:
        client.get(LIST)
    for n in range(3, 9):
        a_task(title=f"Task {n}", points=n + 1)
    with CaptureQueriesContext(connection) as many:
        client.get(LIST)
    assert len(many) == len(few)


def test_editing_the_points_after_the_finish_does_not_change_what_was_credited(client, person, editor):
    task = a_task(points=5, due_on="2099-01-01")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, **JSON)
    client.post(LIST + f"{task.id}/complete/", {}, **JSON)
    client.force_login(editor)
    client.put(LIST + f"{task.id}/", body(points=60), **JSON)
    assert Task.objects.get().points == 60
    assert TaskClaim.objects.get().points == 5


# --- The admin. ---------------------------------------------------------------

@pytest.fixture
def boss(db):
    return get_user_model().objects.create_superuser(username="r@example.com", email="r@example.com", password="x")


def test_the_admin_lists_a_task_s_points_and_edits_them(client, boss):
    from dashboard.admin import TaskAdmin
    assert "points" in TaskAdmin.list_display
    task = a_task(points=2)
    client.force_login(boss)
    page = client.get(f"/admin/dashboard/task/{task.id}/change/")
    assert 'name="points"' in page.content.decode()


def test_the_admin_shows_a_claim_s_points_and_does_not_edit_them(client, boss, person):
    task = a_task(points=2)
    held = TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now(), points=2)
    client.force_login(boss)
    page = client.get(f"/admin/dashboard/taskclaim/{held.id}/change/").content.decode()
    assert 'name="points"' not in page
    assert "field-points" in page


def test_a_claim_marked_done_in_the_admin_is_credited_the_task_s_points(client, boss, person):
    task = a_task(points=3)
    held = TaskClaim.objects.create(user=person, task=task)
    client.force_login(boss)
    got = client.post(f"/admin/dashboard/taskclaim/{held.id}/change/", {
        "user": person.id, "task": task.id,
        "completed_at_0": "2026-12-01", "completed_at_1": "10:00:00"})
    assert got.status_code == 302
    held.refresh_from_db()
    assert held.points == 3


def test_a_claim_cleared_in_the_admin_holds_no_points(client, boss, person):
    task = a_task(points=3)
    held = TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now(), points=3)
    client.force_login(boss)
    got = client.post(f"/admin/dashboard/taskclaim/{held.id}/change/", {
        "user": person.id, "task": task.id, "completed_at_0": "", "completed_at_1": ""})
    assert got.status_code == 302
    held.refresh_from_db()
    assert (held.completed_at, held.points) == (None, None)
