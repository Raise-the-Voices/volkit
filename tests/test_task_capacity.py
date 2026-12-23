"""A task that several people can take: the places, who may take the last one,
and what each person's claim does on its own."""

import pytest
from django.contrib.auth import get_user_model

from conftest import EMBED
from dashboard.models import Task, TaskClaim

LIST = "/api/tasks/"
JSON = "application/json"


@pytest.fixture
def people(db):
    return [get_user_model().objects.create_user(username=f"p{i}@example.com", email=f"p{i}@example.com",
                                                   first_name=f"P{i}")
            for i in range(4)]


def a_task(capacity=1):
    return Task.objects.create(title="Write the report", description="It is short.", tags=["a"], capacity=capacity)


def claim(client, who, task):
    client.force_login(who)
    return client.post(f"{LIST}{task.id}/claim/", {}, content_type=JSON, **EMBED)


def release(client, who, task):
    client.force_login(who)
    return client.delete(f"{LIST}{task.id}/claim/", **EMBED)


def finish(client, who, task):
    client.force_login(who)
    return client.post(f"{LIST}{task.id}/complete/", {}, content_type=JSON, **EMBED)


def undo(client, who, task):
    client.force_login(who)
    return client.delete(f"{LIST}{task.id}/complete/", **EMBED)


def test_with_one_place_the_second_person_is_refused(client, people):
    task = a_task(1)
    assert claim(client, people[0], task).status_code == 200
    refused = claim(client, people[1], task)
    assert refused.status_code == 409
    assert refused.json()["claimed_by"]["name"] == "P0"
    assert TaskClaim.objects.count() == 1


def test_with_three_places_three_people_take_it_and_the_fourth_is_refused(client, people):
    task = a_task(3)
    for person in people[:3]:
        assert claim(client, person, task).status_code == 200
    refused = claim(client, people[3], task)
    assert refused.status_code == 409
    body = refused.json()
    assert (body["full"], body["taken"], body["capacity"]) == (True, 3, 3)
    assert "claimed_by" not in body, "a group task passes on no names"
    assert TaskClaim.objects.filter(task=task).count() == 3


def test_the_same_person_asking_twice_holds_one_place(client, people):
    task = a_task(3)
    claim(client, people[0], task)
    again = claim(client, people[0], task)
    assert again.status_code == 200
    assert TaskClaim.objects.filter(task=task).count() == 1


def test_a_place_that_was_let_go_can_be_taken_again(client, people):
    task = a_task(2)
    claim(client, people[0], task)
    claim(client, people[1], task)
    assert claim(client, people[2], task).status_code == 409
    assert release(client, people[0], task).status_code == 204
    assert claim(client, people[2], task).status_code == 200
    assert sorted(TaskClaim.objects.values_list("user__username", flat=True)) == [
        "p1@example.com", "p2@example.com"]


def test_a_finished_claim_still_holds_its_place(client, people):
    task = a_task(2)
    claim(client, people[0], task)
    claim(client, people[1], task)
    finish(client, people[0], task)
    assert claim(client, people[2], task).status_code == 409


def test_a_finished_claim_cannot_be_let_go(client, people):
    task = a_task(2)
    claim(client, people[0], task)
    finish(client, people[0], task)
    assert release(client, people[0], task).status_code == 409
    assert TaskClaim.objects.filter(task=task).count() == 1


def test_each_person_finishes_and_undoes_their_own_claim(client, people):
    task = a_task(3)
    for person in people[:3]:
        claim(client, person, task)
    finish(client, people[0], task)
    finish(client, people[1], task)
    done = lambda: sorted(TaskClaim.objects.filter(task=task, completed_at__isnull=False)
                          .values_list("user__username", flat=True))
    assert done() == ["p0@example.com", "p1@example.com"]
    assert undo(client, people[0], task).status_code == 204
    assert done() == ["p1@example.com"]


def test_someone_who_holds_no_place_cannot_finish_or_undo(client, people):
    task = a_task(3)
    claim(client, people[0], task)
    assert finish(client, people[1], task).status_code == 403
    assert undo(client, people[1], task).status_code == 403


def test_letting_go_of_a_place_you_do_not_hold_changes_nothing(client, people):
    task = a_task(3)
    claim(client, people[0], task)
    assert release(client, people[1], task).status_code == 204
    assert TaskClaim.objects.filter(task=task).count() == 1


def test_with_one_place_another_person_cannot_let_it_go(client, people):
    task = a_task(1)
    claim(client, people[0], task)
    assert release(client, people[1], task).status_code == 403
    assert TaskClaim.objects.count() == 1


# --- What the list says about a task's places. -------------------------------

def row_for(client, who, task):
    client.force_login(who)
    return next(r for r in client.get(LIST).json()["tasks"] if r["id"] == f"local:{task.id}")


def test_a_task_of_one_place_says_what_it_always_said(client, people):
    task = a_task(1)
    claim(client, people[0], task)
    finish(client, people[0], task)
    seen = row_for(client, people[1], task)
    assert seen["capacity"] == 1
    assert (seen["taken"], seen["done_count"], seen["full"]) == (1, 1, True)
    assert seen["claimed"] is False and seen["completed"] is True
    assert seen["claimed_by"] == {"name": "P0", "is_you": False}
    assert seen["completed_by"] == {"name": "P0", "is_you": False}


def test_a_group_task_has_counts_and_no_other_names(client, people):
    task = a_task(3)
    claim(client, people[0], task)
    claim(client, people[1], task)
    finish(client, people[1], task)
    seen = row_for(client, people[2], task)
    assert (seen["capacity"], seen["taken"], seen["done_count"], seen["full"]) == (3, 2, 1, False)
    assert seen["claimed"] is False and seen["completed"] is False
    assert seen["claimed_by"] is None and seen["completed_by"] is None
    assert "p0@example.com" not in str(seen) and "p1@example.com" not in str(seen)
    assert "P0" not in str(seen) and "P1" not in str(seen)


def test_a_holder_of_a_group_task_sees_only_themselves(client, people):
    task = a_task(3)
    claim(client, people[0], task)
    claim(client, people[1], task)
    finish(client, people[1], task)
    mine = row_for(client, people[1], task)
    assert mine["claimed"] is True and mine["completed"] is True
    assert mine["claimed_by"] == {"name": "P1", "is_you": True}
    assert mine["completed_by"] == {"name": "P1", "is_you": True}
    unfinished = row_for(client, people[0], task)
    assert unfinished["claimed"] is True and unfinished["completed"] is False
    assert unfinished["completed_by"] is None
    assert "P1" not in str(unfinished)


def test_a_group_task_is_full_for_those_who_hold_no_place(client, people):
    task = a_task(2)
    claim(client, people[0], task)
    claim(client, people[1], task)
    assert row_for(client, people[2], task)["full"] is True
    assert row_for(client, people[0], task)["full"] is False, "a holder is not shut out"
    release(client, people[0], task)
    assert row_for(client, people[2], task)["full"] is False


def test_a_full_task_is_still_on_the_list(client, people):
    full = a_task(1)
    free = Task.objects.create(title="Another", description="d", tags=["a"], capacity=2)
    claim(client, people[0], full)
    client.force_login(people[1])
    ids = [r["id"] for r in client.get(LIST).json()["tasks"]]
    assert set(ids) == {f"local:{full.id}", f"local:{free.id}"}


def test_the_list_puts_the_readers_finished_group_task_last(client, people):
    first = a_task(2)
    second = Task.objects.create(title="Second", description="d", tags=["a"], capacity=2)
    claim(client, people[0], first)
    finish(client, people[0], first)
    client.force_login(people[0])
    ids = [r["id"] for r in client.get(LIST).json()["tasks"]]
    assert ids == [f"local:{second.id}", f"local:{first.id}"]
    # Somebody else's finish does not move it for a reader who has not done it.
    client.force_login(people[1])
    ids = [r["id"] for r in client.get(LIST).json()["tasks"]]
    assert ids == [f"local:{second.id}", f"local:{first.id}"], "the model's own order"


def test_the_task_detail_carries_the_same_facts(client, people):
    task = a_task(2)
    claim(client, people[0], task)
    client.force_login(people[1])
    got = client.get(f"{LIST}{task.id}/").json()
    assert (got["capacity"], got["taken"], got["full"], got["claimed_by"]) == (2, 1, False, None)


# --- The editor sets the places. ---------------------------------------------

def body(**over):
    task = {"title": "T", "description": "D", "team": "", "tags": ["a"], "minutes": 30, "due_on": "2099-01-01",
            "certificate": None, "url": "", "capacity": 4}
    task.update(over)
    return task


def test_an_editor_writes_a_task_with_places(client, editor):
    client.force_login(editor)
    made = client.post(LIST, body(), content_type=JSON, **EMBED)
    assert made.status_code == 201 and made.json()["capacity"] == 4
    assert Task.objects.get().capacity == 4


def test_a_task_written_without_places_has_one(client, editor):
    client.force_login(editor)
    data = body()
    del data["capacity"]
    assert client.post(LIST, data, content_type=JSON, **EMBED).json()["capacity"] == 1


@pytest.mark.parametrize("value", [0, 501, -1, "x"])
def test_the_api_refuses_places_outside_the_limits(client, editor, value):
    client.force_login(editor)
    refused = client.post(LIST, body(capacity=value), content_type=JSON, **EMBED)
    assert refused.status_code == 400 and "capacity" in refused.json()


def test_the_api_refuses_places_below_the_people_who_hold_the_task(client, editor, people):
    task = a_task(3)
    claim(client, people[0], task)
    claim(client, people[1], task)
    client.force_login(editor)
    refused = client.put(f"{LIST}{task.id}/", body(capacity=1), content_type=JSON, **EMBED)
    assert refused.status_code == 400
    assert refused.json()["capacity"] == ["2 people already hold this task."]
    task.refresh_from_db()
    assert task.capacity == 3
    assert client.put(f"{LIST}{task.id}/", body(capacity=2), content_type=JSON, **EMBED).status_code == 200


def test_the_editor_sees_the_counts_after_saving(client, editor, people):
    task = a_task(3)
    claim(client, people[0], task)
    client.force_login(editor)
    saved = client.put(f"{LIST}{task.id}/", body(capacity=5), content_type=JSON, **EMBED).json()
    assert (saved["capacity"], saved["taken"]) == (5, 1)


# --- Certificates and the staff's list keep counting each person's own. -------

def test_two_people_finishing_a_group_task_each_get_their_own_progress(client, people):
    from dashboard.certificates import certificate_progress
    from dashboard.models import Certificate
    certificate = Certificate.objects.create(name="Advocate", slug="advocate", tasks_required=2)
    task = a_task(2)
    task.certificate = certificate
    task.save()
    claim(client, people[0], task)
    claim(client, people[1], task)
    finish(client, people[0], task)
    assert certificate_progress(people[0], certificate)["done"] == 1
    assert certificate_progress(people[1], certificate)["done"] == 0
    finish(client, people[1], task)
    assert certificate_progress(people[1], certificate)["done"] == 1
    undo(client, people[0], task)
    assert certificate_progress(people[0], certificate)["done"] == 0
    assert certificate_progress(people[1], certificate)["done"] == 1


def test_the_completions_page_lists_each_persons_own_finish(client, editor, people):
    task = a_task(3)
    for person in people[:3]:
        claim(client, person, task)
    finish(client, people[0], task)
    finish(client, people[2], task)
    client.force_login(editor)
    page = client.get("/tasks/completions/").content.decode()
    assert page.count(task.title) == 2
    assert ">P0<" in page and ">P2<" in page and ">P1<" not in page


def test_an_editor_archives_a_group_task_from_the_completions_page(client, editor, people):
    task = a_task(3)
    claim(client, people[0], task)
    claim(client, people[1], task)
    finish(client, people[0], task)
    done = TaskClaim.objects.get(completed_at__isnull=False)
    client.force_login(editor)
    assert client.post(f"/tasks/completions/{done.id}/delete/").status_code == 302
    assert Task.objects.get().active is False
    assert TaskClaim.objects.count() == 2
    assert TaskClaim.objects.filter(completed_at__isnull=False).count() == 1


# --- The task's own page. -----------------------------------------------------

def page(client, who, task):
    client.force_login(who)
    return client.get(f"/tasks/{task.id}/").content.decode()


def test_the_page_of_a_group_task_gives_the_counts_to_the_component(client, people):
    task = a_task(5)
    claim(client, people[0], task)
    claim(client, people[1], task)
    finish(client, people[1], task)
    html = page(client, people[2], task)
    assert 'data-capacity="5"' in html and 'data-taken="2"' in html and 'data-done-count="1"' in html
    assert 'data-full="0"' in html and 'data-held="0"' in html
    assert "There is room" in html
    assert "p0@example.com" not in html and "p1@example.com" not in html
    assert "P0" not in html and "P1" not in html


def test_the_page_of_a_full_group_task_says_full(client, people):
    task = a_task(2)
    claim(client, people[0], task)
    claim(client, people[1], task)
    html = page(client, people[2], task)
    assert 'data-full="1"' in html and "Full. Every place is taken." in html
    assert "p0@example.com" not in html
    assert "P0" not in html


def test_the_page_of_a_group_task_tells_a_holder_what_they_did(client, people):
    task = a_task(3)
    claim(client, people[0], task)
    assert "You have this task." in page(client, people[0], task)
    finish(client, people[0], task)
    html = page(client, people[0], task)
    assert "You finished this task." in html and 'data-completed="1"' in html and 'data-claimed="1"' in html
    assert 'data-completed="0"' in page(client, people[1], task)


def test_the_page_of_a_task_of_one_place_still_names_the_holder(client, people):
    task = a_task(1)
    claim(client, people[0], task)
    html = page(client, people[1], task)
    assert "Taken by P0." in html
    assert 'data-capacity="1"' in html and 'data-held="1"' in html


def test_the_form_asks_for_the_places_within_the_models_limits():
    from pathlib import Path
    from dashboard.models import CAPACITY_MAX, CAPACITY_MIN
    html = (Path(__file__).resolve().parents[1] / "dashboard/templates/dashboard/next.html").read_text()
    assert 'name="capacity" type="number"' in html
    assert f'min="{CAPACITY_MIN}" max="{CAPACITY_MAX}" step="1" value="1"' in html
