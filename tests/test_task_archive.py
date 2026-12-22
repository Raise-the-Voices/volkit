"""A task with a claim is never deleted: it is archived. What a person finished
stays on record, so points and a certificate's progress never go down."""

import pytest
from django.utils import timezone

from conftest import EMBED
from dashboard.models import Task, TaskClaim

LIST = "/api/tasks/"


def a_task(title="Write the report", **over):
    return Task.objects.create(title=title, description="It is short.", **over)


def took(person, task, done=False):
    return TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now() if done else None,
                                    points=1 if done else None)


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


# --- The Django admin. ---------------------------------------------------------

@pytest.fixture
def admin_client(client, db):
    from django.contrib.auth import get_user_model
    boss = get_user_model().objects.create_superuser(username="boss@example.com", email="boss@example.com", password="x")
    client.force_login(boss)
    return client


@pytest.mark.parametrize("done", [False, True])
def test_the_admin_refuses_to_delete_a_task_with_a_claim(admin_client, person, done):
    task = a_task()
    took(person, task, done=done)
    page = admin_client.post("/admin/dashboard/task/", {
        "action": "delete_selected", "_selected_action": [task.id], "post": "yes"})
    assert page.status_code == 200
    text = page.content.decode().lower()
    assert "cannot delete task" in text
    assert Task.objects.count() == 1 and TaskClaim.objects.count() == 1


def test_the_admin_refuses_the_delete_page_of_a_task_with_a_claim(admin_client, person):
    task = a_task()
    took(person, task)
    url = f"/admin/dashboard/task/{task.id}/delete/"
    assert admin_client.get(url).status_code == 200
    assert admin_client.post(url, {"post": "yes"}).status_code == 200
    assert Task.objects.count() == 1 and TaskClaim.objects.count() == 1


def test_the_admin_still_deletes_a_task_nobody_took(admin_client):
    task = a_task()
    admin_client.post("/admin/dashboard/task/", {
        "action": "delete_selected", "_selected_action": [task.id], "post": "yes"})
    assert not Task.objects.exists()


def test_the_admin_archives_selected_tasks(admin_client, person):
    mine, other_task = a_task(), a_task(title="Other")
    took(person, mine, done=True)
    got = admin_client.post("/admin/dashboard/task/", {
        "action": "archive", "_selected_action": [mine.id, other_task.id]}, follow=True)
    assert got.status_code == 200
    assert "2 tasks archived." in got.content.decode()
    assert not Task.objects.filter(active=True).exists()
    assert TaskClaim.objects.count() == 1


def test_the_admin_does_not_delete_a_finished_claim(admin_client, person):
    done = took(person, a_task(), done=True)
    bulk = admin_client.post("/admin/dashboard/taskclaim/", {
        "action": "delete_selected", "_selected_action": [done.id], "post": "yes"})
    assert bulk.status_code == 403
    assert admin_client.post(f"/admin/dashboard/taskclaim/{done.id}/delete/", {"post": "yes"}).status_code == 403
    assert TaskClaim.objects.count() == 1


def test_the_admin_can_remove_an_unfinished_claim(admin_client, person):
    held = took(person, a_task())
    admin_client.post(f"/admin/dashboard/taskclaim/{held.id}/delete/", {"post": "yes"})
    assert not TaskClaim.objects.exists()


# --- An archived task: who can still open it. ----------------------------------

def archived(person, done=True, **over):
    task = a_task(active=False, **over)
    took(person, task, done=done)
    return task


def test_a_holder_opens_an_archived_task_page_without_buttons(client, person):
    task = archived(person)
    client.force_login(person)
    got = client.get(f"/tasks/{task.id}/")
    assert got.status_code == 200
    page = got.content.decode()
    assert "Archived" in page and "This task is archived." in page
    assert "volkit-task-actions" not in page


def test_someone_else_gets_nothing_for_an_archived_task_page(client, person, other):
    task = archived(person)
    client.force_login(other)
    assert client.get(f"/tasks/{task.id}/").status_code == 404


def test_an_unarchived_task_page_still_has_its_buttons(client, person):
    task = a_task()
    client.force_login(person)
    page = client.get(f"/tasks/{task.id}/").content.decode()
    assert "<volkit-task-actions" in page and "Archived" not in page


def test_the_api_reads_an_archived_task_for_its_holder_only(client, person, other):
    task = archived(person)
    client.force_login(person)
    assert client.get(f"{LIST}{task.id}/").status_code == 200
    client.force_login(other)
    assert client.get(f"{LIST}{task.id}/").status_code == 404


def test_the_list_hides_archived_tasks_even_from_their_holder(client, person):
    archived(person)
    on_offer = a_task(title="Still on offer")
    client.force_login(person)
    assert [t["title"] for t in client.get(LIST).json()["tasks"]] == [on_offer.title]


def test_nobody_claims_or_finishes_an_archived_task(client, person, other):
    task = archived(person, done=False)
    client.force_login(other)
    assert client.post(f"{LIST}{task.id}/claim/", {}, content_type="application/json", **EMBED).status_code == 404
    client.force_login(person)
    assert client.post(f"{LIST}{task.id}/complete/", {}, content_type="application/json", **EMBED).status_code == 404


# --- What a finished claim of an archived task still counts for. ---------------

def test_certificate_progress_keeps_an_archived_tasks_finish(client, person, editor):
    from dashboard.certificates import certificate_progress
    from dashboard.models import Certificate
    cert = Certificate.objects.create(name="Advocate", slug="advocate", tasks_required=2)
    mine = a_task(certificate=cert)
    took(person, mine, done=True)
    took(person, a_task(title="Second", certificate=cert), done=True)
    assert certificate_progress(person, cert)["done"] == 2
    client.force_login(editor)
    assert client.delete(f"{LIST}{mine.id}/", **EMBED).status_code == 200
    assert certificate_progress(person, cert)["done"] == 2
    client.force_login(person)
    row = next(r for r in client.get("/api/me/certificates/").json()["certificates"] if r["id"] == "advocate")
    assert row["progress"] == 2 and row["state"] == "ready"


def test_the_activity_feed_keeps_an_archived_tasks_finish(client, person):
    archived(person, title="Archived work")
    client.force_login(person)
    got = client.get("/api/activity/mine/").json()
    assert "Archived work" in str(got)


@pytest.mark.django_db
def test_a_link_cannot_take_a_task_off_the_board(client, django_user_model):
    staff = django_user_model.objects.create_user("staff-get", is_staff=True)
    client.force_login(staff)
    assert client.get("/tasks/completions/1/delete/").status_code == 405


@pytest.mark.django_db
def test_an_archived_finish_cannot_be_undone(client, django_user_model):
    user = django_user_model.objects.create_user("finisher")
    task = Task.objects.create(title="Old", active=False)
    TaskClaim.objects.create(user=user, task=task, completed_at=timezone.now(), points=1)
    client.force_login(user)
    assert client.delete(f"/api/tasks/{task.pk}/complete/").status_code == 409
    assert TaskClaim.objects.get(task=task).points == 1
