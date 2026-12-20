"""A task with a claim is never deleted: it is archived. What a person finished
stays on record, so points and a certificate's progress never go down."""

import pytest
from django.utils import timezone

from conftest import EMBED
from dashboard.models import Task, TaskClaim

LIST = "/api/tasks/"


def a_task(**over):
    return Task.objects.create(title="Write the report", description="It is short.", **over)


def took(person, task, done=False):
    return TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now() if done else None)


# --- The editor's DELETE. ------------------------------------------------------

def test_a_task_nobody_took_is_deleted_as_before(client, editor):
    task = a_task()
    client.force_login(editor)
    assert client.delete(f"{LIST}{task.id}/", **EMBED).status_code == 204
    assert not Task.objects.exists()


@pytest.mark.parametrize("done", [False, True])
def test_a_task_with_a_claim_is_archived_not_deleted(client, editor, person, done):
    task = a_task()
    took(person, task, done=done)
    client.force_login(editor)
    got = client.delete(f"{LIST}{task.id}/", **EMBED)
    assert got.status_code == 200
    assert got.json() == {"id": task.id, "archived": True}
    task.refresh_from_db()
    assert task.active is False
    assert (TaskClaim.objects.get().completed_at is not None) is done
    assert TaskClaim.objects.count() == 1


def test_archiving_twice_is_the_same_as_once(client, editor, person):
    task = a_task()
    took(person, task, done=True)
    client.force_login(editor)
    first = client.delete(f"{LIST}{task.id}/", **EMBED)
    second = client.delete(f"{LIST}{task.id}/", **EMBED)
    assert first.status_code == second.status_code == 200
    assert second.json()["archived"] is True
    assert Task.objects.count() == 1 and TaskClaim.objects.count() == 1


def test_a_volunteer_cannot_archive_a_task(client, person, other):
    task = a_task()
    took(other, task)
    client.force_login(person)
    assert client.delete(f"{LIST}{task.id}/", **EMBED).status_code == 403
    task.refresh_from_db()
    assert task.active is True


def test_signed_out_cannot_archive_a_task(client, db, person):
    task = a_task()
    took(person, task)
    assert client.delete(f"{LIST}{task.id}/", **EMBED).status_code == 401
    task.refresh_from_db()
    assert task.active is True


def test_an_unknown_task_is_not_found(client, editor):
    client.force_login(editor)
    assert client.delete(f"{LIST}999/", **EMBED).status_code == 404


# --- The staff's "take a task off the board" on /tasks/completions/. -----------

def test_the_completions_page_archives_and_keeps_the_finish(client, editor, person):
    task = a_task()
    done = took(person, task, done=True)
    client.force_login(editor)
    assert client.post(f"/tasks/completions/{done.id}/delete/").status_code == 302
    task.refresh_from_db()
    assert task.active is False
    done.refresh_from_db()
    assert done.completed_at is not None
    page = client.get("/tasks/completions/").content.decode()
    assert task.title in page
    assert "Off the board" in page
    assert "Take this task off the board" not in page


def test_an_unarchived_task_offers_the_button(client, editor, person):
    task = a_task()
    took(person, task, done=True)
    client.force_login(editor)
    page = client.get("/tasks/completions/").content.decode()
    assert "Take this task off the board" in page
    assert "Off the board" not in page.replace("Take this task off the board", "")


def test_archiving_from_the_completions_page_twice_changes_nothing(client, editor, person):
    task = a_task()
    done = took(person, task, done=True)
    client.force_login(editor)
    for _ in range(2):
        assert client.post(f"/tasks/completions/{done.id}/delete/").status_code == 302
    assert Task.objects.count() == 1 and TaskClaim.objects.count() == 1
    assert Task.objects.get().active is False


# --- The model: a claim holds its task. ----------------------------------------

def test_a_task_with_a_claim_cannot_be_deleted(person):
    from django.db.models import ProtectedError
    task = a_task()
    took(person, task)
    with pytest.raises(ProtectedError):
        task.delete()
    assert Task.objects.count() == 1 and TaskClaim.objects.count() == 1


def test_a_task_with_no_claim_still_deletes(db):
    task = a_task()
    task.delete()
    assert not Task.objects.exists()


def test_deleting_an_account_still_removes_its_claims(person):
    task = a_task()
    took(person, task)
    person.delete()
    assert not TaskClaim.objects.exists()
    assert Task.objects.count() == 1
