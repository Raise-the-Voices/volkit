"""The migration that gives a task a deadline: a task written before it has none,
and going back loses only the date."""

import datetime

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("dashboard", "0016_task_capacity")]
AFTER = [("dashboard", "0017_task_due_on")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.fixture
def at_before():
    apps = migrate(BEFORE)
    yield apps
    migrate([("dashboard", MigrationExecutor(connection).loader.graph.leaf_nodes("dashboard")[0][1])])


@pytest.mark.django_db(transaction=True)
def test_an_old_task_has_no_deadline_and_keeps_its_words(at_before):
    pk = at_before.get_model("dashboard", "Task").objects.create(
        title="A task", description="Do it.", capacity=3).pk
    after = migrate(AFTER).get_model("dashboard", "Task").objects.get(pk=pk)
    assert (after.title, after.capacity, after.due_on) == ("A task", 3, None)


@pytest.mark.django_db(transaction=True)
def test_after_it_a_task_keeps_a_date(at_before):
    task = migrate(AFTER).get_model("dashboard", "Task").objects.create(
        title="A task", description="Do it.", due_on=datetime.date(2027, 1, 14))
    task.refresh_from_db()
    assert task.due_on == datetime.date(2027, 1, 14)


@pytest.mark.django_db(transaction=True)
def test_going_back_keeps_the_task(at_before):
    after = migrate(AFTER)
    pk = after.get_model("dashboard", "Task").objects.create(
        title="A task", description="Do it.", due_on=datetime.date(2027, 1, 14)).pk
    back = migrate(BEFORE).get_model("dashboard", "Task")
    assert back.objects.get(pk=pk).title == "A task"
    assert "due_on" not in [f.name for f in back._meta.get_fields()]
