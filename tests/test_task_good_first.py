"""A good first task: the editor marks it, the row says so, and a volunteer who has
finished nothing yet is shown it before the other tasks."""

import json

import pytest
from django.utils import timezone

from conftest import EMBED
from dashboard.models import Task, TaskClaim

LIST = "/api/tasks/"


def body(**over):
    task = {"title": "Share the post", "description": "It takes a minute.", "team": "", "tags": [],
            "minutes": 5, "due_on": "2099-01-01", "certificate": None, "url": ""}
    task.update(over)
    return task


def titles(client):
    return [t["title"] for t in client.get(LIST).json()["tasks"]]


def finish(user, task):
    return TaskClaim.objects.create(user=user, task=task, completed_at=timezone.now(), points=task.points)


@pytest.mark.django_db
def test_a_task_is_not_a_first_task_until_the_editor_says_so():
    assert Task.objects.create(title="t", description="d").good_first is False


def test_the_row_says_what_the_editor_marked(client, person):
    Task.objects.create(title="Plain", description="d", order=1)
    Task.objects.create(title="Begin here", description="d", order=2, good_first=True)
    client.force_login(person)
    rows = {t["title"]: t for t in client.get(LIST).json()["tasks"]}
    assert rows["Begin here"]["good_first"] is True
    assert rows["Plain"]["good_first"] is False


def test_someone_who_has_finished_nothing_sees_it_first(client, person):
    Task.objects.create(title="Hard", description="d", order=1)
    Task.objects.create(title="Begin here", description="d", order=2, good_first=True)
    Task.objects.create(title="Also hard", description="d", order=3)
    client.force_login(person)
    assert titles(client) == ["Begin here", "Hard", "Also hard"]


def test_someone_who_has_finished_a_task_gets_the_order_as_it_was(client, person):
    done = Task.objects.create(title="Done before", description="d", order=0, capacity=5)
    Task.objects.create(title="Hard", description="d", order=1)
    Task.objects.create(title="Begin here", description="d", order=2, good_first=True)
    finish(person, done)
    client.force_login(person)
    got = client.get(LIST).json()["tasks"]
    assert [t["title"] for t in got] == ["Hard", "Begin here", "Done before"]
    # It is still marked: the word is the editor's, said to everyone.
    assert got[1]["good_first"] is True


def test_a_task_the_reader_holds_still_comes_before_it(client, person):
    mine = Task.objects.create(title="Mine", description="d", order=5)
    Task.objects.create(title="Begin here", description="d", order=1, good_first=True)
    TaskClaim.objects.create(user=person, task=mine)
    client.force_login(person)
    assert titles(client) == ["Mine", "Begin here"]


def test_with_no_task_marked_the_order_is_unchanged(client, person):
    Task.objects.create(title="One", description="d", order=1)
    Task.objects.create(title="Two", description="d", order=2)
    client.force_login(person)
    assert titles(client) == ["One", "Two"]


def test_the_editor_marks_it_and_takes_the_mark_back(client, editor):
    client.force_login(editor)
    made = client.post(LIST, json.dumps(body(good_first=True)), content_type="application/json", **EMBED)
    assert made.status_code == 201, made.content
    task = Task.objects.get()
    assert task.good_first is True
    changed = client.put(f"/api/tasks/{task.id}/", json.dumps(body(good_first=False)),
                         content_type="application/json", **EMBED)
    assert changed.status_code == 200, changed.content
    task.refresh_from_db()
    assert task.good_first is False


def test_a_task_written_without_the_mark_has_none(client, editor):
    client.force_login(editor)
    assert client.post(LIST, json.dumps(body()), content_type="application/json", **EMBED).status_code == 201
    assert Task.objects.get().good_first is False


def test_a_volunteer_cannot_mark_one(client, person):
    task = Task.objects.create(title="t", description="d", due_on="2099-01-01")
    client.force_login(person)
    got = client.put(f"/api/tasks/{task.id}/", json.dumps(body(good_first=True)),
                     content_type="application/json", **EMBED)
    assert got.status_code == 403
    task.refresh_from_db()
    assert task.good_first is False


def test_the_page_says_it_for_a_marked_task_only(client, person):
    marked = Task.objects.create(title="Begin here", description="d", good_first=True)
    plain = Task.objects.create(title="Plain", description="d")
    client.force_login(person)
    assert "Good first task" in client.get(f"/tasks/{marked.id}/").content.decode()
    assert "Good first task" not in client.get(f"/tasks/{plain.id}/").content.decode()


def test_the_form_has_the_tick(client, editor):
    client.force_login(editor)
    page = client.get("/").content.decode()
    assert 'name="good_first" type="checkbox"' in page
