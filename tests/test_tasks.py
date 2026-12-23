"""The tasks a started can pick up: the list, the editor's changes, and one
person's claim. An editor is the staff of this app; a started reads."""

import json
import re
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone

from conftest import called, EMBED
from dashboard.models import Certificate, Task, TaskClaim

LIST = "/api/tasks/"
ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
HOME = ROOT / "dashboards" / "home.json"


def body(**over):
    """A task as the form sends it."""
    task = {
        "title": "Search for news about Khalid M.",
        "description": "His case has had no update since April.",
        "team": "Sudan team",
        "tags": ["research"],
        "minutes": 30,
        "due_on": "2099-01-01",
        "certificate": None,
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


def test_the_answer_names_the_board(client, person, settings):
    """Where the board is: the address a started picks another task from."""
    settings.VOLKIT_TASK_BOARD_URL = "https://tasks.example"
    client.force_login(person)
    assert client.get(LIST).json()["board_url"] == "https://tasks.example"


def test_the_board_link_is_https_only(client, person, settings):
    """An address that is not https is not a link a browser follows."""
    settings.VOLKIT_TASK_BOARD_URL = "http://tasks.example"
    client.force_login(person)
    assert client.get(LIST).json()["board_url"] == ""


def test_no_board_means_no_board_link(client, person, settings):
    settings.VOLKIT_TASK_BOARD_URL = ""
    client.force_login(person)
    assert client.get(LIST).json()["board_url"] == ""


def a_board_task(**over):
    """A task, as the board answers with it."""
    task = {
        "ref": 4,
        "title": "confirm with Jihad",
        "status": "New",
        "is_closed": False,
        "finished_date": "",
        "assignee": {"name": "", "initials": ""},
        "tags": [],
        "story_ref": 1,
        "story_subject": "Create cal event",
        "kind": "task",
        "project_slug": "sudan",
        "project_name": "Sudan",
        "modified_date": "2026-05-17T20:50:08.929Z",
        "description": "",
        "url": "https://tasks.example/project/sudan/task/4",
    }
    task.update(over)
    return task


def with_the_board(rows):
    """The board's answer, without the network."""
    from unittest import mock

    from dashboard import tasks as tasks_module
    return mock.patch.object(tasks_module, "board_tasks", return_value=rows)


def test_the_two_sources_are_kept_apart(client, person):
    """The board's tasks and this app's own are in two lists, so a reader is
    never shown one for the other."""
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    with with_the_board([a_board_task()]):
        got = client.get(LIST).json()
    assert [t["title"] for t in got["board_tasks"]] == ["confirm with Jihad"]
    assert [t["title"] for t in got["tasks"]] == ["Write the report"]


def test_the_board_s_task_is_read_only_here(client, person):
    """A task from the board is read here and the work is done there: it has no
    page of this app's own and none of a local task's claim keys.

    What it says is the board's own: its description and the address of its
    page there, so the work is done where the task lives."""
    client.force_login(person)
    with with_the_board([a_board_task()]):
        got = client.get(LIST).json()
    row = got["board_tasks"][0]
    assert row["source"] == "board"
    assert "page_url" not in row
    assert "claimed" not in row
    assert "completed" not in row
    assert row["url"] == "https://tasks.example/project/sudan/task/4"


def test_the_board_s_task_carries_its_own_description(client, person):
    """The card shows what the board says the task is: its description, as the
    board's own words."""
    client.force_login(person)
    with with_the_board([a_board_task(description="Ask the team what is needed.")]):
        got = client.get(LIST).json()
    assert got["board_tasks"][0]["description"] == "Ask the team what is needed."


def test_a_board_task_with_no_description_says_nothing(client, person):
    """A task with nothing written about it is still shown; it just says
    less."""
    client.force_login(person)
    with with_the_board([a_board_task(description="")]):
        got = client.get(LIST).json()
    assert got["board_tasks"][0]["description"] == ""


def test_the_two_sources_have_ids_of_their_own(client, person):
    """A row's id says where it came from, so one can never be taken for the
    other."""
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    with with_the_board([a_board_task()]):
        got = client.get(LIST).json()
    assert got["board_tasks"][0]["id"] == "board:sudan:task:4"
    assert got["tasks"][0]["id"].startswith("local:")


def test_a_story_is_told_from_a_task_with_the_same_number(client, person):
    """The board counts tasks and stories apart, so the kind is in the id and
    two rows with one number are two rows."""
    client.force_login(person)
    rows = [a_board_task(ref=1, kind="task"), a_board_task(ref=1, kind="story")]
    with with_the_board(rows):
        got = client.get(LIST).json()["board_tasks"]
    assert [r["id"] for r in got] == ["board:sudan:task:1", "board:sudan:story:1"]
    assert [r["kind"] for r in got] == ["task", "story"]


def test_a_row_says_which_project_it_is_on(client, person):
    client.force_login(person)
    with with_the_board([a_board_task(project_name="Sudan")]):
        row = client.get(LIST).json()["board_tasks"][0]
    assert row["project_name"] == "Sudan"
    assert row["project_slug"] == "sudan"


@pytest.mark.parametrize("kind", ["task", "story"])
def test_a_board_id_addresses_nothing_of_this_app_s_own(client, person, kind):
    """Only a task of this app's own has a page, a claim, a completion: the
    addresses take its number, and a board's row has none that is the same."""
    client.force_login(person)
    mine = Task.objects.create(title="Write the report", description="It is short.")
    other = f"board:sudan:{kind}:{mine.id}"
    with with_the_board([a_board_task(ref=mine.id, kind=kind)]):
        assert client.get(f"/api/tasks/{other}/").status_code == 404
        for tail in ("claim/", "complete/"):
            assert client.post(f"/api/tasks/{other}/{tail}", {}, content_type="application/json",
                               **EMBED).status_code == 404
        assert client.delete(f"/api/tasks/{other}/claim/", **EMBED).status_code == 404
    assert not TaskClaim.objects.exists()


def test_a_board_task_cannot_be_claimed(client, person):
    """The claim takes a task of this app's own, by its number. A board task
    has no number here, so it cannot be addressed."""
    client.force_login(person)
    with with_the_board([a_board_task()]):
        assert client.post("/api/tasks/4/claim/", {}, content_type="application/json",
                           **EMBED).status_code == 404


def test_a_board_that_cannot_be_read_leaves_this_app_s_own_list_alone(client, person):
    """The board down: this app's own list is still there."""
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    with with_the_board([]):
        got = client.get(LIST).json()
    assert got["board_tasks"] == []
    assert [t["title"] for t in got["tasks"]] == ["Write the report"]


def test_the_board_s_tasks_are_not_written_to(client, person):
    """This app never writes to the board: there is no endpoint for it."""
    client.force_login(person)
    with with_the_board([a_board_task()]):
        got = client.get(LIST).json()
    assert "board" not in str(got["tasks"])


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


# --- Who holds a task: one started at a time. -------------------------------

def test_a_task_is_held_by_one_person_at_a_time(client, person, other):
    """Two volunteers do not work on the same task: the second one is refused."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    assert client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED).status_code == 200
    client.force_login(other)
    assert client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED).status_code == 409
    assert TaskClaim.objects.count() == 1


def test_the_claim_tells_who_holds_the_task(client, person, other):
    """The other volunteers see who has it, so nobody duplicates the work."""
    called(person, "Ann Lee")
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    client.force_login(other)
    row = client.get(LIST).json()["tasks"][0]
    assert row["claimed"] is False, "it is not the reader's"
    assert row["claimed_by"]["name"] == "Ann Lee"
    assert row["claimed_by"]["is_you"] is False


def test_the_holder_sees_their_own_claim(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    row = client.get(LIST).json()["tasks"][0]
    assert row["claimed"] is True
    assert row["claimed_by"]["is_you"] is True


def test_a_free_task_has_no_holder(client, person):
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    row = client.get(LIST).json()["tasks"][0]
    assert row["claimed_by"] is None
    assert row["completed"] is False
    assert row["completed_by"] is None


def test_the_holder_s_name_is_never_invented(client, db):
    """A person with no name and no email is called by their username, and a
    name is never made up."""
    nameless = get_user_model().objects.create_user(username="started-7", email="")
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(nameless)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    assert client.get(LIST).json()["tasks"][0]["claimed_by"]["name"] == "started-7"


def test_a_claim_of_a_task_that_is_not_offered_is_refused(client, person):
    """A task that is not on offer cannot be picked up."""
    task = Task.objects.create(title="Old one", description="It is done.", active=False)
    client.force_login(person)
    assert client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED).status_code == 404


def test_a_claim_twice_by_the_same_person_is_the_same_claim(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    first = client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    second = client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    assert first.status_code == 200
    assert second.status_code == 200
    assert TaskClaim.objects.count() == 1


def test_the_refusal_says_who_has_the_task(client, person, other):
    """The answer to a refused claim names the holder: the volunteer knows who
    to ask."""
    called(person, "Ann Lee")
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    client.force_login(other)
    got = client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    assert got.json()["claimed_by"]["name"] == "Ann Lee"


def test_a_person_cannot_release_somebody_elses_claim(client, person, other):
    """A claim cannot be taken away from the person who holds it."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    client.force_login(other)
    assert client.delete(LIST + f"{task.id}/claim/", **EMBED).status_code == 403
    assert TaskClaim.objects.count() == 1


def test_releasing_a_task_nobody_holds_is_fine(client, person):
    """Letting go of nothing changes nothing."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    assert client.delete(LIST + f"{task.id}/claim/", **EMBED).status_code == 204
    assert TaskClaim.objects.count() == 0


def done_task(client, person):
    """A task its holder has claimed and marked as done."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    client.post(LIST + f"{task.id}/complete/", {}, content_type="application/json", **EMBED)
    return task


def test_a_task_that_is_done_cannot_be_let_go(client, person):
    task = done_task(client, person)
    got = client.delete(LIST + f"{task.id}/claim/", **EMBED)
    assert got.status_code == 409
    # The conflict's body is strings, as the claim's own refusal is.
    assert got.json()["completed"] == "True"
    assert got.json()["detail"] == "This task is done; it stays done."
    claim = TaskClaim.objects.get()
    assert claim.completed_at is not None


def test_a_task_that_is_done_is_still_not_free(client, person, other):
    task = done_task(client, person)
    client.delete(LIST + f"{task.id}/claim/", **EMBED)
    client.force_login(other)
    assert client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED).status_code == 409


def test_the_staff_cannot_let_a_done_task_go_either(client, person, editor):
    task = done_task(client, person)
    client.force_login(editor)
    # Not the holder: refused as before. The staff remove a task from the completions page.
    assert client.delete(LIST + f"{task.id}/claim/", **EMBED).status_code == 403
    assert TaskClaim.objects.get().completed_at is not None


def test_the_completions_page_still_sees_a_refused_release(client, person, editor):
    task = done_task(client, person)
    client.delete(LIST + f"{task.id}/claim/", **EMBED)
    client.force_login(editor)
    assert task.title in client.get("/tasks/completions/").content.decode()


def ids(client):
    return [row["title"] for row in client.get(LIST).json()["tasks"]]


def make_tasks(*titles):
    return [Task.objects.create(title=t, description="x", order=i) for i, t in enumerate(titles)]


def finish(client, who, task):
    client.force_login(who)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    client.post(LIST + f"{task.id}/complete/", {}, content_type="application/json", **EMBED)


def test_the_open_tasks_come_before_the_done_ones(client, person, other):
    a, b, c, d = make_tasks("a", "b", "c", "d")
    finish(client, person, a)
    finish(client, other, c)
    client.force_login(person)
    assert ids(client) == ["b", "d", "a", "c"]


def test_a_task_taken_and_not_done_keeps_its_place(client, person):
    a, b, c = make_tasks("a", "b", "c")
    client.force_login(person)
    client.post(LIST + f"{a.id}/claim/", {}, content_type="application/json", **EMBED)
    assert ids(client) == ["a", "b", "c"]


def test_a_task_the_reader_holds_comes_first(client, person, other):
    a, b, c, d = make_tasks("a", "b", "c", "d")
    client.force_login(person)
    for task in (d, b):
        client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    # Their own two first, in the model's order, then the others as they were.
    assert ids(client) == ["b", "d", "a", "c"]
    # Nobody else's list moves: a task somebody holds keeps its place for them.
    client.force_login(other)
    assert ids(client) == ["a", "b", "c", "d"]


def test_a_held_task_that_is_finished_goes_with_the_done_ones(client, person):
    a, b, c = make_tasks("a", "b", "c")
    finish(client, person, b)
    client.post(LIST + f"{c.id}/claim/", {}, content_type="application/json", **EMBED)
    assert ids(client) == ["c", "a", "b"]


def test_a_place_of_a_group_task_is_held_only_by_the_reader_who_took_it(client, person, other):
    a, b = make_tasks("a", "b")
    Task.objects.filter(pk=b.pk).update(capacity=5)
    client.force_login(other)
    client.post(LIST + f"{b.id}/claim/", {}, content_type="application/json", **EMBED)
    assert ids(client) == ["b", "a"]
    client.force_login(person)
    assert ids(client) == ["a", "b"]


def test_with_no_done_task_the_order_is_the_models(client, person):
    make_tasks("a", "b", "c")
    client.force_login(person)
    assert ids(client) == ["a", "b", "c"]


def test_with_only_done_tasks_the_order_is_the_models(client, person):
    a, b = make_tasks("a", "b")
    finish(client, person, a)
    finish(client, person, b)
    assert ids(client) == ["a", "b"]


def test_everyone_sees_who_did_a_done_task(client, person, other):
    called(person, "Ann Lee")
    a, b = make_tasks("a", "b")
    finish(client, person, a)
    client.force_login(other)
    client.post(LIST + f"{b.id}/claim/", {}, content_type="application/json", **EMBED)
    client.force_login(person)
    client.force_login(other)
    seen = {r["title"]: r for r in client.get(LIST).json()["tasks"]}
    assert seen["a"]["completed"] is True
    assert seen["a"]["completed_by"]["name"] == "Ann Lee"
    assert seen["a"]["completed_by"]["is_you"] is False
    assert seen["b"]["completed"] is False
    assert seen["b"]["claimed_by"]["is_you"] is True


# --- Taking a done back. ----------------------------------------------------

def undo(client, task):
    return client.delete(LIST + f"{task.id}/complete/", **EMBED)


def test_the_holder_can_undo_a_done(client, person, other):
    task = done_task(client, person)
    assert undo(client, task).status_code == 204
    claim = TaskClaim.objects.get()
    assert claim.completed_at is None
    assert claim.user_id == person.id
    client.force_login(other)
    assert client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED).status_code == 409


def test_after_an_undo_the_holder_can_release_or_finish_again(client, person):
    task = done_task(client, person)
    first = TaskClaim.objects.get().completed_at
    undo(client, task)
    client.post(LIST + f"{task.id}/complete/", {}, content_type="application/json", **EMBED)
    assert TaskClaim.objects.get().completed_at >= first
    undo(client, task)
    assert client.delete(LIST + f"{task.id}/claim/", **EMBED).status_code == 204
    assert TaskClaim.objects.count() == 0


def test_an_undo_of_a_task_that_is_not_done_changes_nothing(client, person):
    task = Task.objects.create(title="Write the report", description="x")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    assert undo(client, task).status_code == 204
    claim = TaskClaim.objects.get()
    assert claim.completed_at is None and claim.user_id == person.id


def test_only_the_holder_can_undo_a_done(client, person, other, editor):
    task = done_task(client, person)
    for who in (other, editor):
        client.force_login(who)
        assert undo(client, task).status_code == 403
    assert TaskClaim.objects.get().completed_at is not None


def test_an_undo_when_nothing_is_held_is_refused(client, person):
    task = Task.objects.create(title="Write the report", description="x")
    client.force_login(person)
    assert undo(client, task).status_code == 403


def test_an_undo_needs_a_sign_in(client, person):
    task = done_task(client, person)
    client.logout()
    assert undo(client, task).status_code in (401, 403)
    assert TaskClaim.objects.get().completed_at is not None


def test_after_an_undo_everyone_sees_the_task_open_and_in_order(client, person, other):
    called(person, "Ann Lee")
    a, b, c = make_tasks("a", "b", "c")
    finish(client, person, a)
    client.force_login(person)
    assert ids(client) == ["b", "c", "a"]
    undo(client, a)
    client.force_login(other)
    rows = client.get(LIST).json()["tasks"]
    assert [r["title"] for r in rows] == ["a", "b", "c"]
    assert rows[0]["completed"] is False
    assert rows[0]["claimed_by"]["name"] == "Ann Lee"


def test_an_undo_takes_the_task_out_of_the_completions_and_the_count(client, person, editor):
    from dashboard.certificates import certificate_progress
    from dashboard.models import Certificate
    case_advocate = Certificate.objects.get(slug="case-advocate")
    task = done_task(client, person)
    task.certificate = case_advocate
    task.save()
    assert certificate_progress(person, case_advocate)["done"] == 1
    undo(client, task)
    assert certificate_progress(person, case_advocate)["done"] == 0
    client.force_login(editor)
    assert task.title not in client.get("/tasks/completions/").content.decode()
    client.force_login(person)
    client.post(LIST + f"{task.id}/complete/", {}, content_type="application/json", **EMBED)
    assert certificate_progress(person, case_advocate)["done"] == 1
    client.force_login(editor)
    assert task.title in client.get("/tasks/completions/").content.decode()


# --- Marking a task as done. --------------------------------------------------

def test_a_task_can_be_marked_as_done(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    got = client.post(LIST + f"{task.id}/complete/", {}, content_type="application/json", **EMBED)
    assert got.status_code == 200
    assert TaskClaim.objects.get().completed_at is not None


def test_only_the_holder_can_mark_a_task_as_done(client, person, other):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    client.force_login(other)
    got = client.post(LIST + f"{task.id}/complete/", {}, content_type="application/json", **EMBED)
    assert got.status_code == 403
    assert TaskClaim.objects.get().completed_at is None


def test_a_task_cannot_be_marked_as_done_without_a_claim(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    got = client.post(LIST + f"{task.id}/complete/", {}, content_type="application/json", **EMBED)
    assert got.status_code == 403


def test_marking_a_task_as_done_twice_keeps_the_first_time(client, person):
    """The first time it was done is the time it was done."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    client.post(LIST + f"{task.id}/complete/", {}, content_type="application/json", **EMBED)
    first = TaskClaim.objects.get().completed_at
    client.post(LIST + f"{task.id}/complete/", {}, content_type="application/json", **EMBED)
    assert TaskClaim.objects.get().completed_at == first


def test_a_completed_task_still_holds_its_claim(client, person, other):
    """A finished task is not handed to somebody else behind the holder's back."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    client.post(LIST + f"{task.id}/complete/", {}, content_type="application/json", **EMBED)
    client.force_login(other)
    assert client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED).status_code == 409


def test_the_list_says_a_task_is_done(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    client.post(LIST + f"{task.id}/complete/", {}, content_type="application/json", **EMBED)
    row = client.get(LIST).json()["tasks"][0]
    assert row["completed"] is True
    assert row["completed_by"]["name"] == "a@example.com"
    assert row["completed_by"]["is_you"] is True


def test_the_task_s_page_is_in_the_answer(client, person):
    """The card's "open the task" link points at the task's own page."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    assert client.get(LIST).json()["tasks"][0]["page_url"].endswith(f"/tasks/{task.id}/")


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


def test_the_section_is_there_when_there_is_a_task(client, started):
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(started)
    page = client.get("/").content.decode()
    assert "<volkit-do-this-next" in page
    assert "Do this next" in page


def test_the_section_is_there_when_the_board_has_a_task(client, started):
    """The board's tasks are something to do: the section is there for them
    too, even when this app's own list is empty."""
    client.force_login(started)
    from unittest import mock

    from dashboard import tasks as tasks_module
    with mock.patch.object(tasks_module, "board_tasks", return_value=[a_board_task()]):
        page = client.get("/").content.decode()
    assert "<volkit-do-this-next" in page
    assert "Do this next" in page


def test_the_section_is_there_when_the_board_has_only_a_story(client, started):
    """The board's work may be a user story: it is something to do as well."""
    client.force_login(started)
    from unittest import mock

    from dashboard import tasks as tasks_module
    with mock.patch.object(tasks_module, "board_tasks",
                           return_value=[a_board_task(kind="story", ref=1, story_ref=None)]):
        page = client.get("/").content.decode()
    assert "<volkit-do-this-next" in page


def test_the_section_is_there_for_untagged_board_rows_when_no_tag_is_set(client, started, settings):
    """With no tag, the listed projects decide: an untagged row is something to do."""
    settings.VOLKIT_TASK_BOARD_TAG = ""
    client.force_login(started)
    from unittest import mock

    from dashboard import tasks as tasks_module
    with mock.patch.object(tasks_module, "board_tasks", return_value=[a_board_task(tags=[])]):
        page = client.get("/").content.decode()
    assert "<volkit-do-this-next" in page


def test_the_section_stays_when_the_board_has_nothing_and_we_have_nothing(client, started):
    client.force_login(started)
    from unittest import mock

    from dashboard import tasks as tasks_module
    with mock.patch.object(tasks_module, "board_tasks", return_value=[]):
        assert "<volkit-do-this-next" in client.get("/").content.decode()


def test_the_add_button_is_for_the_editor_only(client, started, editor):
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(started)
    assert "data-next-add" not in client.get("/").content.decode()
    client.force_login(editor)
    editor_page = client.get("/").content.decode()
    assert "data-next-add" in editor_page
    assert 'id="next-dialog"' in editor_page


# --- The task's own page: what a started reads before they start. ----------

def test_the_task_s_page_is_there(client, person):
    task = Task.objects.create(title="Write the report",
                               description="His case has had no update since April.")
    client.force_login(person)
    page = client.get(f"/tasks/{task.id}/").content.decode()
    assert "Write the report" in page
    assert "His case has had no update since April." in page


def test_the_task_s_page_needs_a_sign_in(client, person):
    """The page says who holds the task, so it is not a public page."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.logout()
    assert client.get(f"/tasks/{task.id}/").status_code == 302


def test_the_task_s_page_says_who_holds_it(client, person, other):
    called(person, "Ann Lee")
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    client.force_login(other)
    page = client.get(f"/tasks/{task.id}/").content.decode()
    assert "Taken by" in page
    assert "Ann Lee" in page


def test_the_task_s_page_says_who_did_a_done_task(client, person, other):
    called(person, "Ann Lee")
    task = done_task(client, person)
    client.force_login(other)
    assert "Done by Ann Lee" in client.get(f"/tasks/{task.id}/").content.decode()


def test_the_task_s_page_says_a_task_is_free_when_nobody_holds_it(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    assert "Free" in client.get(f"/tasks/{task.id}/").content.decode()


def test_the_task_s_page_tells_the_actions_whether_the_task_is_held(client, person, other):
    """The row of buttons has to know that somebody holds the task, or it would
    offer a claim button for a task that is already taken."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    client.post(LIST + f"{task.id}/claim/", {}, content_type="application/json", **EMBED)
    client.force_login(other)
    page = client.get(f"/tasks/{task.id}/").content.decode()
    assert 'data-held="1"' in page

    # A task nobody holds: the claim button is the right one.
    free = Task.objects.create(title="Another one", description="It is short.")
    page = client.get(f"/tasks/{free.id}/").content.decode()
    assert 'data-held="0"' in page


def test_the_task_s_page_names_the_holder(client, person, other):
    """The row of buttons is told who holds the task, so it can say so."""
    called(other, "Sam Ode")
    task = Task.objects.create(title="Write the report", description="It is short.")
    TaskClaim.objects.create(user=other, task=task)
    client.force_login(person)
    page = client.get(f"/tasks/{task.id}/").content.decode()
    assert 'data-held="1"' in page
    assert 'data-holder="Sam Ode"' in page
    assert "Taken by Sam Ode" in page


def test_the_task_s_page_has_the_link_to_the_board(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.",
                               url="https://cases.example/khalid")
    client.force_login(person)
    assert 'href="https://cases.example/khalid"' in client.get(f"/tasks/{task.id}/").content.decode()


def test_the_task_s_page_says_how_long_the_task_takes(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.", minutes=45)
    client.force_login(person)
    assert "45 minutes" in client.get(f"/tasks/{task.id}/").content.decode()


def test_the_task_s_page_shows_the_reader_s_own_certificate_count(client, person, other, counted_by_tasks):
    """The count on the page is the reader's own: how many of the certificate's
    tasks they have done. It is never anybody else's. (A certificate counted by its
    tasks; one with levels counts points: tests/test_task_page_certificate.py.)"""
    case_advocate = Certificate.objects.get(slug="case-advocate")
    task = Task.objects.create(title="Write the report", description="It is short.",
                               certificate=case_advocate)
    # The other person has done one of the certificate's tasks.
    done = Task.objects.create(title="Another one", description="It is short.",
                               certificate=case_advocate)
    claim = TaskClaim.objects.create(user=other, task=done)
    claim.completed_at = timezone.now()
    claim.points = 1
    claim.save()

    client.force_login(person)
    assert "0 of 5 done" in client.get(f"/tasks/{task.id}/").content.decode()

    # The other person's page says their own count, not this person's.
    client.force_login(other)
    assert "1 of 5 done" in client.get(f"/tasks/{task.id}/").content.decode()


def test_the_task_s_page_leaves_out_the_certificate_line_when_it_does_not_count(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(person)
    assert "Certificate" not in client.get(f"/tasks/{task.id}/").content.decode()


# --- The staff's list of what has been done. ---------------------------------

def test_a_volunteer_cannot_see_the_completions_page(client, person):
    """The staff's list is the staff's: the check is the same one they have
    everywhere else."""
    client.force_login(person)
    assert client.get("/tasks/completions/").status_code == 403


def test_the_completions_page_lists_what_was_done(client, editor):
    task = Task.objects.create(title="Write the report", description="It is short.")
    person = get_user_model().objects.create_user(username="a@example.com", email="a@example.com")
    claim = TaskClaim.objects.create(user=person, task=task)
    claim.completed_at = timezone.now()
    claim.points = 1
    claim.save()
    client.force_login(editor)
    page = client.get("/tasks/completions/").content.decode()
    assert "a@example.com" in page
    assert "Write the report" in page


def test_the_completions_page_says_when_there_is_nothing(client, editor):
    client.force_login(editor)
    assert "No task has been marked as done yet" in client.get("/tasks/completions/").content.decode()


def test_the_completions_page_names_the_person_the_way_the_rest_of_the_app_does(client, editor):
    """The name of a person is written in one place, so the staff's list says the
    same name as the task's page does."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    person = get_user_model().objects.create_user(username="started-7",
                                                   email="", first_name="Tara",
                                                   last_name="Osei")
    claim = TaskClaim.objects.create(user=person, task=task)
    claim.completed_at = timezone.now()
    claim.points = 1
    claim.save()
    client.force_login(editor)
    assert "Tara Osei" in client.get("/tasks/completions/").content.decode()


def test_an_editor_archives_a_task_from_the_completions_page(client, editor):
    task = Task.objects.create(title="Write the report", description="It is short.")
    person = get_user_model().objects.create_user(username="a@example.com", email="a@example.com")
    claim = TaskClaim.objects.create(user=person, task=task)
    claim.completed_at = timezone.now()
    claim.points = 1
    claim.save()
    client.force_login(editor)
    assert client.post(f"/tasks/completions/{claim.id}/delete/").status_code == 302
    task.refresh_from_db()
    assert task.active is False
    claim.refresh_from_db()
    assert claim.completed_at is not None


def test_the_completions_page_delete_is_for_staff_only(client, person, other):
    task = Task.objects.create(title="Write the report", description="It is short.")
    claim = TaskClaim.objects.create(user=other, task=task)
    claim.completed_at = timezone.now()
    claim.points = 1
    claim.save()
    client.force_login(person)
    assert client.post(f"/tasks/completions/{claim.id}/delete/").status_code == 403
    assert Task.objects.exists()


# --- The editor's form: the markup a person reads, and the styles behind it. ---

def _rules(css):
    """The rules of a stylesheet: (selector, declarations)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [(s.strip(), dict(re.findall(r"([-\w]+)\s*:\s*([^;]+);", body)))
            for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
            for s in selector.split(",")]


def _declarations(css, selector):
    """What one selector says."""
    for name, decls in _rules(css):
        if name == selector:
            return decls
    raise AssertionError("no rule for %s" % selector)


def _theme():
    """The theme's tokens: name -> value."""
    css = (STATIC / "embed" / "theme.css").read_text()
    block = re.search(r":root\s*\{(.*?)\}", css, re.S)
    return {name: value.strip()
            for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", block.group(1))}


def _rgb(value):
    """A colour as (r, g, b): a hex value, or the name of a theme token."""
    if value.startswith("--"):
        value = _theme()[value]
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _lum(colour):
    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = colour
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _ratio(one, other):
    """How well two colours can be read against each other."""
    first, second = _lum(one), _lum(other)
    return (max(first, second) + 0.05) / (min(first, second) + 0.05)


def _size(declaration):
    """The size a rule says, in pixels."""
    token = re.search(r"--theme-size-[\w-]+", declaration).group(0)
    return float(_theme()[token].replace("px", ""))


BUTTON_RULES = (".btn", ".btn:hover", ".next-add",
                ".btn.next-add:hover", ".btn.next-add:active")


def _on_the_button(css, state):
    """What lands on the "+ Add a task" button, in this state."""
    winners = {}
    for order, (selector, decls) in enumerate(_rules(css)):
        if selector not in BUTTON_RULES:
            continue
        if (":hover" in selector or ":active" in selector) and state != "hover":
            continue
        weight = (len(re.findall(r"\.[\w-]+", selector))
                  + len(re.findall(r":(?!:)[\w-]+", selector)), order)
        for prop, value in decls.items():
            if prop not in winners or winners[prop][0] < weight:
                winners[prop] = (weight, value)
    return {prop: value for prop, (_, value) in winners.items()}


def test_the_add_button_sits_in_the_head_row(client, editor):
    """The button sits inside the section, on the same row as the band's name,
    within the section's own width: the title and the button are read
    together, and the button is not pushed out to the edge of the page, away
    from the task cards."""
    client.force_login(editor)
    page = client.get("/").content.decode()
    assert "next-add-row" not in page
    section = re.search(r'<section class="card next-section".*?</section>', page, re.S)
    assert section, "the section is not there"
    head = re.search(r'<div class="next-head">(.*?)<volkit-do-this-next', section.group(0), re.S)
    assert head, "the head row is not there"
    assert "data-next-add" in head.group(1), "the add button is not on the head row"
    assert "Do this next" in head.group(1), "the band's name is not on the head row"
    band = re.search(r'<section class="dash-band[^"]*"[^>]*>(.*?)</section>', page, re.S)
    assert band, "the band's row is not there"
    assert "data-next-add" not in band.group(1), "the button is on the band's row as well"
    assert "Do this next" not in band.group(1), "the band's name is said twice"


def test_the_form_has_a_way_out(client, editor):
    """A close button at the top, besides Escape and the backdrop."""
    client.force_login(editor)
    page = client.get("/").content.decode()
    assert 'data-next-close' in page
    assert 'aria-label="Close"' in page


def test_a_task_that_is_not_there_has_nothing_to_delete(client, editor):
    """Adding a task: no delete button, and no deletion to confirm."""
    client.force_login(editor)
    page = client.get("/").content.decode()
    assert re.search(r"<button[^>]*data-next-delete[^>]*hidden", page)
    assert re.search(r"data-next-confirm[^>]*hidden", page)


def test_every_field_is_named(client, editor):
    """Every field has a label a screen reader reads, and the same name on it."""
    client.force_login(editor)
    page = client.get("/").content.decode()
    fields = re.findall(r'<(?:input|textarea)\b[^>]*name="([^"]+)"[^>]*>', page)
    assert fields
    for name in fields:
        tag = re.search(r'<(?:input|textarea)\b[^>]*name="%s"[^>]*>' % name, page).group(0)
        assert 'aria-label="' in tag, name
        identifier = re.search(r'id="([^"]+)"', tag).group(1)
        assert '<label class="field-label" for="%s"' % identifier in page, name


def test_each_dialog_form_has_a_place_for_what_is_wrong_with_the_save(client, editor):
    # The open dialog covers the card's own status line, so the form says it itself.
    client.force_login(editor)
    page = client.get("/").content.decode()
    for name in ("next", "events", "amplify"):
        form = page.split(f'id="{name}-form"')[1].split("</form>")[0]
        assert form.count('data-error="form" role="alert" hidden') == 1, name


def test_a_hidden_row_of_the_form_stays_hidden():
    """The form's rows are laid out as flex rows, and `hidden` loses to a
    display rule: the stylesheet puts `hidden` back."""
    css = (STATIC / "dashboard.css").read_text()
    for dialog in (".next-dialog", ".amplify-dialog"):
        assert re.search(r"%s[^{]*\[hidden\][^{]*\{[^}]*display:\s*none" % re.escape(dialog),
                         css, re.S), dialog


def test_the_add_button_can_be_read_when_it_is_hovered():
    """It used to go dark under the pointer, with dark text on it."""
    css = (STATIC / "dashboard.css").read_text()
    for state in ("rest", "hover"):
        on = _on_the_button(css, state)
        text = _rgb(re.search(r"--theme-[\w-]+", on["color"]).group(0))
        fill = on["background"]
        back = _rgb("--theme-bg") if "transparent" in fill else _rgb(
            re.search(r"--theme-[\w-]+", fill).group(0))
        assert _ratio(text, back) >= 4.5, "%s: %s on %s" % (state, on["color"], fill)


def test_the_modal_s_title_is_bigger_than_a_field_s_label():
    css = (STATIC / "dashboard.css").read_text()
    title = _declarations(css, ".next-dialog-title")
    label = _declarations(css, ".field-label")
    assert _size(title["font"]) > _size(label["font"])


# --- Where the section sits, and what it holds. ---

def test_nothing_in_the_list_touches():
    """There is room between the pills, between the button and the link, and
    between the editor's two controls. The room is a step of the theme."""
    css = (STATIC / "dashboard.css").read_text()
    for selector in (".next-head", ".next-meta", ".next-actions", ".next-item-edit"):
        gaps = [decls.get("gap") for name, decls in _rules(css) if name == selector]
        assert gaps, "%s has no rule" % selector
        for gap in gaps:
            assert gap and re.fullmatch(r"var\(--theme-space-\d+\)", gap), \
                "%s has no room between its parts: %r" % (selector, gap)


def test_the_section_is_the_second_card_of_the_dashboard():
    """Getting started is on the left, in the sidebar; Do this next is the
    first card of the grid, beside it: not a band of its own above the columns."""
    cards = json.loads(HOME.read_text())["cards"]
    order = [c["id"] for c in cards]
    assert order.index("getting-started") < order.index("do-this-next")
    widths = {c["id"]: c.get("w") for c in cards}
    assert widths["getting-started"] is None, "the sidebar's width is the page's"
    assert widths["do-this-next"] == 7


def test_the_section_is_inside_the_grid(client, started):
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(started)
    page = client.get("/").content.decode()
    grid = page.index("<dashboard-grid")
    end = page.index("</dashboard-grid>")
    card = page.index('data-card="do-this-next"')
    assert grid < card < end, "the section is not a card of the grid"


def test_the_getting_started_card_is_in_the_sidebar(client, started):
    """It is the page's own column, beside the grid: it stays in view while the
    page scrolls, and the volunteer cannot drag it about."""
    client.force_login(started)
    page = client.get("/").content.decode()
    side = page.index('<aside class="dash-side">')
    end = page.index("</aside>")
    card = page.index('data-card="getting-started"')
    assert side < card < end, "Getting started is not in the sidebar"
    assert page.index("<dashboard-grid") > end, "the sidebar is not beside the grid"


def test_the_section_is_a_card_of_its_own(client, started):
    Task.objects.create(title="Write the report", description="It is short.")
    client.force_login(started)
    page = client.get("/").content.decode()
    tag = re.search(r'<section class="[^"]*next-section[^"]*"[^>]*data-card="do-this-next"[^>]*>', page)
    assert tag, "the section is not a card of the grid"
    assert 'data-w="7"' in tag.group(0)


def test_every_task_is_in_the_list(client, person):
    """Every task is in the list: the first of each kind to begin with, the rest
    one click away. Nothing is behind a picker."""
    js = (STATIC / "next.js").read_text()
    assert "tasks.slice(0, VISIBLE)" in js, \
        "the list is not built from the tasks"
    assert "tasks.slice(VISIBLE)" in js, "the rest of the tasks are not in the list"
    assert "this.expanded" in js, "the list never opens"
    assert "next-picker" not in js, "the tasks are behind a button again"
    assert "next-edit-row" not in js, "the tasks are in a row of their own again"


def test_the_list_shows_one_of_each_kind_to_begin_with():
    """A long list stretches the page down, so the list shows one of each kind
    to begin with and the rest is one click away. The two kinds are the
    board's tasks and this app's own, and each is a list of its own."""
    js = (STATIC / "next.js").read_text()
    assert re.search(r"var VISIBLE = \d+;", js), "the list has no cap"
    cap = int(re.search(r"var VISIBLE = (\d+);", js).group(1))
    assert cap == 1, "the list shows %d tasks of each kind to begin with" % cap
    assert "From the task board" in js, "the board's tasks have no list of their own"
    assert "Added here" in js, "this app's own tasks have no list of their own"
    # The rest is drawn, and counted, only when a group holds something back.
    assert "if (parts.rest.length)" in js, "the button shows even with nothing to open"
    assert "Read more (" in js, "the button does not say how many are waiting"


def test_the_button_that_opens_the_list_is_accessible():
    """It says what it does, and to what: the state and the list it points at."""
    js = (STATIC / "next.js").read_text()
    assert "aria-expanded" in js, "the button does not say whether the list is open"
    assert "aria-controls" in js, "the button does not point at the list"
    assert "list.id = this.listId" in js, "the list has no id to point at"
    assert "button.type = 'button'" in js, "the button submits something"


def test_the_card_is_not_built_twice_when_the_grid_moves_it():
    """The grid takes a card off the page and puts it back when it arranges the
    page. A card that is connected again keeps what it had: a list the reader
    opened stays open."""
    js = (STATIC / "next.js").read_text()
    assert "if (this.started) return;" in js, "the card is built again when it moves"
    assert "this.started = true;" in js, "the card does not know it is built"


def test_a_task_that_was_just_saved_is_on_show():
    """The list opens if the task that was just saved is not among the ones on
    show: it is there to be read."""
    js = (STATIC / "next.js").read_text()
    assert "host.fresh" in js, "the list does not look for the task that was saved"
    assert "this.expanded = true" in js, "the list does not open for it"


def test_the_classes_the_list_uses_are_styled():
    """A class the script puts on the page has a rule in the stylesheet."""
    js = (STATIC / "next.js").read_text()
    css = (STATIC / "dashboard.css").read_text()
    for name in ("next-list", "next-item", "next-item-new", "next-task-title",
                 "next-task-why", "next-meta", "next-chip", "next-actions",
                 "next-item-edit", "next-alt", "next-more", "next-empty",
                 "next-help", "next-status"):
        assert name in js, "%s is not used by the script" % name
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


def test_a_group_s_heading_carries_no_mark():
    """A group's heading says what the group is. The mock's heading is words
    and nothing else, so no mark is drawn beside it: a drawn mark says nothing
    the heading does not already say."""
    css = (STATIC / "dashboard.css").read_text()
    assert ".next-group-label::before" not in css, "the heading carries a mark"
    # The heading is drawn, not put in the page: the script adds no element of
    # its own, so the heading's words are the heading's words and nothing else.
    js = (STATIC / "next.js").read_text()
    assert "next-mark" not in js, "the mark is an element of its own"
    assert "heading.textContent = label" in js, "the heading does not hold its words"


def test_the_rows_of_a_task_keep_their_own_shape():
    """The rows below a heading are all the same, so the eye has one rail to
    scan. A mark on the heading does not change that."""
    css = (STATIC / "dashboard.css").read_text()
    # No row of a task carries a mark of its own.
    for line in css.splitlines():
        if "::before" in line:
            assert "next-item" not in line, "a row of a task carries a mark of its own"


def test_a_saved_task_is_marked_as_new(client, person):
    """The task that was just saved is the one the eye goes to."""
    js = (STATIC / "next.js").read_text()
    assert "next-item-new" in js
    assert "host.reload(answer.data)" in js, "the list is not read again after a save"


def test_the_newest_task_comes_first(client, person):
    Task.objects.create(title="The older one", description="It is short.")
    Task.objects.create(title="The newer one", description="It is short.")
    client.force_login(person)
    got = client.get(LIST).json()
    assert [t["title"] for t in got["tasks"]] == ["The newer one", "The older one"]


def test_the_order_the_editor_gives_comes_first(client, person):
    Task.objects.create(title="Later", description="It is short.", order=5)
    Task.objects.create(title="Sooner", description="It is short.", order=1)
    client.force_login(person)
    got = client.get(LIST).json()
    assert [t["title"] for t in got["tasks"]] == ["Sooner", "Later"]



@pytest.mark.parametrize("name", ["next-add", "amplify-add", "events-add"])
def test_the_add_button_keeps_its_hover_wherever_it_stands(name):
    """The hover must not depend on the row the button is in: in a row of
    another class, .btn:hover paints the fill the colour of the text."""
    css = (STATIC / "dashboard.css").read_text()
    selectors = {selector for selector, _ in _rules(css)}

    assert {f".btn.{name}:hover", f".btn.{name}:active"} <= selectors
