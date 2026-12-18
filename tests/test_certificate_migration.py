"""The migration that turns the Case Advocate certificate into a row."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("dashboard", "0012_certificates")]
AFTER = [("dashboard", "0013_case_advocate_certificate")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.fixture
def at_before():
    apps = migrate(BEFORE)
    yield apps
    migrate([("dashboard", executor_latest())])


def executor_latest():
    return MigrationExecutor(connection).loader.graph.leaf_nodes("dashboard")[0][1]


@pytest.mark.django_db(transaction=True)
def test_tasks_that_counted_point_at_case_advocate_afterwards(at_before):
    Task = at_before.get_model("dashboard", "Task")
    counted = Task.objects.create(title="a", description="x", counts_toward_certificate=True)
    other = Task.objects.create(title="b", description="x", counts_toward_certificate=False)
    after = migrate(AFTER)
    Certificate = after.get_model("dashboard", "Certificate")
    Task = after.get_model("dashboard", "Task")
    case_advocate = Certificate.objects.get(slug="case-advocate")
    assert (case_advocate.name, case_advocate.tasks_required, case_advocate.active) == ("Case Advocate", 5, True)
    assert Task.objects.get(pk=counted.pk).certificate_id == case_advocate.pk
    assert Task.objects.get(pk=other.pk).certificate_id is None


@pytest.mark.django_db(transaction=True)
def test_going_back_restores_the_boolean(at_before):
    Task = at_before.get_model("dashboard", "Task")
    counted = Task.objects.create(title="a", description="x", counts_toward_certificate=True)
    other = Task.objects.create(title="b", description="x", counts_toward_certificate=False)
    migrate(AFTER)
    back = migrate(BEFORE)
    Task = back.get_model("dashboard", "Task")
    assert Task.objects.get(pk=counted.pk).counts_toward_certificate is True
    assert Task.objects.get(pk=other.pk).counts_toward_certificate is False
