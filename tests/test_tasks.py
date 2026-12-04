"""The tasks a volunteer can pick up: the list, the editor's changes, and one
person's claim. An editor is the staff of this app; a volunteer reads."""

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from conftest import EMBED
from dashboard.models import Task, TaskClaim

LIST = "/api/tasks/"


@pytest.fixture
def editor(db):
    """Someone who may change the tasks."""
    return get_user_model().objects.create_user(
        username="e@example.com", email="e@example.com", is_staff=True)


def body(**over):
    """A task as the form sends it."""
    task = {
        "title": "Search for news about Khalid M.",
        "description": "His case has had no update since April.",
        "team": "Sudan team",
        "tags": ["research"],
        "minutes": 30,
        "counts_toward_certificate": True,
        "url": "https://cases.example/khalid",
    }
    task.update(over)
    return task


def test_signed_out_is_told_to_sign_in(client, db):
    assert client.get(LIST).status_code == 401
    assert client.post(LIST, body(), content_type="application/json", **EMBED).status_code == 401


def test_a_volunteer_reads_the_list(client, person):
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    got = client.get(LIST).json()
    assert [t["title"] for t in got["tasks"]] == ["Write the report"]
    assert got["can_edit"] is False
    assert got["help"] is None


def test_a_task_that_is_not_offered_is_not_in_the_list(client, person):
    Task.objects.create(title="Old one", description="It is done.", active=False)
    client.force_login(person)
    assert client.get(LIST).json()["tasks"] == []


def test_a_volunteer_cannot_write_the_tasks(client, person):
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    assert client.post(LIST, body(), content_type="application/json", **EMBED).status_code == 403
    assert client.put(LIST + "1/", body(), content_type="application/json", **EMBED).status_code == 403
    assert client.delete(LIST + "1/", **EMBED).status_code == 403
    assert Task.objects.count() == 1


def test_an_editor_adds_a_task(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(), content_type="application/json", **EMBED).status_code == 201
    task = Task.objects.get()
    assert task.title == "Search for news about Khalid M."
    assert task.tags == ["research"]
    assert task.minutes == 30
    assert client.get(LIST).json()["can_edit"] is True


def test_an_editor_changes_a_task(client, editor):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(editor)
    assert client.put(LIST + f"{task.id}/", body(title="Write the report, again"),
                       content_type="application/json", **EMBED).status_code == 200
    task.refresh_from_db()
    assert task.title == "Write the report, again"


def test_an_editor_deletes_a_task(client, editor):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(editor)
    assert client.delete(LIST + f"{task.id}/", **EMBED).status_code == 204
    assert not Task.objects.exists()


def test_a_task_that_is_wrong_is_refused_with_the_field(client, editor):
    client.force_login(editor)
    got = client.post(LIST, body(title="  "), content_type="application/json", **EMBED)
    assert got.status_code == 400
    assert "title" in got.json()


def test_a_link_has_to_be_https(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(url="http://cases.example/khalid"),
                       content_type="application/json", **EMBED).status_code == 400
    assert client.post(LIST, body(url="javascript:alert(1)"),
                       content_type="application/json", **EMBED).status_code == 400


def test_the_minutes_are_held_to_the_limits(client, editor):
    client.force_login(editor)
    assert client.post(LIST, body(minutes=0), content_type="application/json", **EMBED).status_code == 400
    assert client.post(LIST, body(minutes=481), content_type="application/json", **EMBED).status_code == 400
    assert client.post(LIST, body(minutes=480), content_type="application/json", **EMBED).status_code == 201


def test_a_claim_is_one_person_s(client, person, other):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    assert client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED).status_code == 200
    assert client.get(LIST).json()["tasks"][0]["claimed"] is True
    client.force_login(other)
    assert client.get(LIST).json()["tasks"][0]["claimed"] is False
    assert TaskClaim.objects.count() == 1


def test_a_claim_can_be_let_go(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    assert client.delete(LIST + f"{task.id}/claim/", **EMBED).status_code == 204
    assert client.get(LIST).json()["tasks"][0]["claimed"] is False


def test_a_claim_of_a_task_that_is_not_there_is_refused(client, person):
    client.force_login(person)
    assert client.post(LIST + "999/claim/", {}, content_type="application/json", **EMBED).status_code == 404


def test_the_model_holds_the_tags_to_the_limit():
    task = Task(title="Write the report", description="It is short.", tags=["one"] * 6)
    with pytest.raises(ValidationError):
        task.full_clean()


def test_the_model_will_not_take_a_link_that_is_not_https():
    task = Task(title="Write the report", description="It is short.", url="http://cases.example/khalid")
    with pytest.raises(ValidationError):
        task.full_clean()


def test_the_section_is_not_there_when_there_is_nothing_to_do(client, person):
    client.force_login(person)
    assert "<volkit-do-this-next" not in client.get("/").content.decode()


def test_the_section_is_there_when_there_is_a_task(client, person):
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    page = client.get("/").content.decode()
    assert "<volkit-do-this-next" in page
    assert "Do this next" in page


def test_the_add_button_is_for_the_editor_only(client, person, editor):
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    assert "data-next-add" not in client.get("/").content.decode()
    client.force_login(editor)
    editor_page = client.get("/").content.decode()
    assert "data-next-add" in editor_page
    assert 'id="next-dialog"' in editor_page
