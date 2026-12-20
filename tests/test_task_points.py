"""Points: a task is worth some, a finished claim holds what it was worth, and a
person's total is the sum of their finished claims."""

import pytest
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from conftest import EMBED
from dashboard import points
from dashboard.models import POINTS_MAX, POINTS_MIN, Task, TaskClaim
from test_tasks import body

LIST = "/api/tasks/"
JSON = {"content_type": "application/json", **EMBED}


def a_task(title="Write the report", **over):
    return Task.objects.create(title=title, description="It is short.", **over)


def claim(client, task):
    return client.post(LIST + f"{task.id}/claim/", {}, **JSON)


def finish(client, task):
    return client.post(LIST + f"{task.id}/complete/", {}, **JSON)


def undo(client, task):
    return client.delete(LIST + f"{task.id}/complete/", **EMBED)


def done(client, person, task):
    client.force_login(person)
    claim(client, task)
    return finish(client, task)


# --- The task's points. -----------------------------------------------------

def test_a_task_is_worth_one_point_unless_said(db):
    assert a_task().points == 1


def test_the_limits_are_named_once():
    assert (POINTS_MIN, POINTS_MAX) == (1, 100)


# --- A claim's points. -------------------------------------------------------

def test_a_claim_holds_no_points_until_it_is_done(client, person):
    task = a_task(points=5)
    client.force_login(person)
    claim(client, task)
    held = TaskClaim.objects.get()
    assert (held.completed_at, held.points) == (None, None)


def test_finishing_a_task_credits_what_it_is_worth(client, person):
    task = a_task(points=5)
    assert done(client, person, task).status_code == 200
    held = TaskClaim.objects.get()
    assert held.completed_at is not None and held.points == 5


def test_finishing_twice_credits_once_and_keeps_the_first_time(client, person):
    task = a_task(points=5)
    done(client, person, task)
    first = TaskClaim.objects.get()
    Task.objects.filter(pk=task.pk).update(points=50)
    assert finish(client, task).status_code == 200
    again = TaskClaim.objects.get()
    assert (again.points, again.completed_at) == (5, first.completed_at)


def test_undoing_a_finish_takes_the_points_back_and_keeps_the_claim(client, person):
    task = a_task(points=5)
    done(client, person, task)
    assert undo(client, task).status_code == 204
    held = TaskClaim.objects.get()
    assert (held.user_id, held.completed_at, held.points) == (person.id, None, None)
    assert points.total(person) == 0


def test_finishing_again_after_an_undo_credits_the_points_then(client, person):
    task = a_task(points=5)
    done(client, person, task)
    undo(client, task)
    Task.objects.filter(pk=task.pk).update(points=8)
    finish(client, task)
    assert TaskClaim.objects.get().points == 8


def test_editing_the_points_after_the_finish_does_not_change_what_was_credited(client, person):
    task = a_task(points=5)
    done(client, person, task)
    Task.objects.filter(pk=task.pk).update(points=60)
    assert TaskClaim.objects.get().points == 5
    assert points.total(person) == 5


def test_each_person_on_a_group_task_is_credited_on_their_own(client, person, other):
    task = a_task(points=4, capacity=3)
    done(client, person, task)
    client.force_login(other)
    claim(client, task)
    assert points.total(other) == 0
    finish(client, task)
    assert (points.total(person), points.total(other)) == (4, 4)


def test_one_person_undoing_on_a_group_task_leaves_the_others_credit(client, person, other):
    task = a_task(points=4, capacity=2)
    done(client, person, task)
    done(client, other, task)
    undo(client, task)
    assert (points.total(person), points.total(other)) == (4, 0)


# --- The database keeps points and the finish together. ----------------------

def test_the_database_refuses_a_finish_without_points(db, person):
    task = a_task()
    with pytest.raises(IntegrityError), transaction.atomic():
        TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now())


def test_the_database_refuses_points_without_a_finish(db, person):
    task = a_task()
    with pytest.raises(IntegrityError), transaction.atomic():
        TaskClaim.objects.create(user=person, task=task, points=3)


def test_the_database_accepts_both_or_neither(db, person, other):
    task = a_task()
    TaskClaim.objects.create(user=person, task=task)
    TaskClaim.objects.create(user=other, task=task, completed_at=timezone.now(), points=3)
    assert TaskClaim.objects.count() == 2


# --- The total. ---------------------------------------------------------------

def test_a_person_with_nothing_finished_has_none(db, person):
    assert points.total(person) == 0


def test_the_total_is_the_sum_of_the_finished_claims_only(client, person):
    done(client, person, a_task("One", points=2))
    done(client, person, a_task("Two", points=5))
    held = a_task("Held", points=90)
    claim(client, held)
    assert points.total(person) == 7


def test_the_total_is_two_queries_however_many_claims(client, person):
    """One for the tasks finished here, one for the board items; never one per claim."""
    for n in range(4):
        done(client, person, a_task(f"T{n}", points=n + 1))
    with CaptureQueriesContext(connection) as seen:
        points.total(person)
    assert len(seen) == 2


def test_an_archived_task_still_counts(client, person):
    task = a_task(points=6)
    done(client, person, task)
    Task.objects.filter(pk=task.pk).update(active=False)
    assert points.total(person) == 6


def test_the_onboarding_list_gives_none(started):
    assert points.total(started) == 0


def test_the_total_is_the_person_s_own(client, person, other):
    done(client, person, a_task(points=6))
    assert points.total(other) == 0
