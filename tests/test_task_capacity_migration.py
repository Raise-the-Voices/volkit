"""The migration that gives a task a capacity: a task written before it holds
one person, and going back works while no task has more than one holder."""

import pytest
from django.db import IntegrityError, connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("dashboard", "0015_ask_region_reason_checked")]
AFTER = [("dashboard", "0016_task_capacity")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.fixture
def at_before():
    apps = migrate(BEFORE)
    yield apps
    migrate([("dashboard", MigrationExecutor(connection).loader.graph.leaf_nodes("dashboard")[0][1])])


def make_task(apps, title="A task"):
    return apps.get_model("dashboard", "Task").objects.create(title=title, description="Do it.")


def make_user(apps, name):
    return apps.get_model("auth", "User").objects.create(username=name)


@pytest.mark.django_db(transaction=True)
def test_an_old_task_has_a_capacity_of_one(at_before):
    pk = make_task(at_before).pk
    after = migrate(AFTER).get_model("dashboard", "Task").objects.get(pk=pk)
    assert (after.title, after.capacity) == ("A task", 1)


@pytest.mark.django_db(transaction=True)
def test_after_it_a_task_can_have_more_than_one_claim(at_before):
    after = migrate(AFTER)
    task = make_task(after)
    claims = after.get_model("dashboard", "TaskClaim")
    claims.objects.create(task=task, user=make_user(after, "a"))
    claims.objects.create(task=task, user=make_user(after, "b"))
    assert claims.objects.filter(task=task).count() == 2


@pytest.mark.django_db(transaction=True)
def test_one_person_still_holds_a_task_once(at_before):
    after = migrate(AFTER)
    task, user = make_task(after), make_user(after, "a")
    claims = after.get_model("dashboard", "TaskClaim")
    claims.objects.create(task=task, user=user)
    with pytest.raises(IntegrityError):
        claims.objects.create(task=task, user=user)


@pytest.mark.django_db(transaction=True)
def test_going_back_works_when_no_task_has_two_holders(at_before):
    after = migrate(AFTER)
    task = make_task(after)
    after.get_model("dashboard", "TaskClaim").objects.create(task=task, user=make_user(after, "a"))
    back = migrate(BEFORE)
    assert back.get_model("dashboard", "TaskClaim").objects.filter(task_id=task.pk).count() == 1
    assert "capacity" not in [f.name for f in back.get_model("dashboard", "Task")._meta.get_fields()]


@pytest.mark.django_db(transaction=True)
def test_going_back_fails_when_a_task_has_two_holders(at_before):
    after = migrate(AFTER)
    task = make_task(after)
    claims = after.get_model("dashboard", "TaskClaim")
    claims.objects.create(task=task, user=make_user(after, "a"))
    claims.objects.create(task=task, user=make_user(after, "b"))
    with pytest.raises(IntegrityError):
        migrate(BEFORE)
    claims.objects.filter(task=task, user__username="b").delete()
    migrate(BEFORE)
