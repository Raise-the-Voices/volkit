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
    return [get_user_model().objects.create_user(username=f"p{i}@example.com", email=f"p{i}@example.com")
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
    assert refused.json()["claimed_by"]["name"] == "p0@example.com"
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
