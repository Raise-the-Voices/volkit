"""The migrations that give a task points: a claim finished before them is
credited what its task is worth, an open claim holds none, and only then does the
database tie the points to the finish."""

import datetime

import pytest
from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("dashboard", "0021_taskclaim_task_protect")]
COLUMNS = [("dashboard", "0022_task_points")]
FILLED = [("dashboard", "0023_taskclaim_points_backfill")]
AFTER = [("dashboard", "0024_taskclaim_points_iff_done")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.fixture
def at_before():
    apps = migrate(BEFORE)
    yield apps
    migrate([("dashboard", MigrationExecutor(connection).loader.graph.leaf_nodes("dashboard")[0][1])])


def old_world(apps):
    """One task with a finished claim, one with an open claim, and one with none."""
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    Task = apps.get_model("dashboard", "Task")
    Claim = apps.get_model("dashboard", "TaskClaim")
    ann = User.objects.create(username="ann@example.com")
    bob = User.objects.create(username="bob@example.com")
    finished = Task.objects.create(title="Finished", description="Do it.")
    open_one = Task.objects.create(title="Open", description="Do it.")
    Task.objects.create(title="Nobody", description="Do it.")
    when = datetime.datetime(2026, 11, 1, 9, 0, tzinfo=datetime.timezone.utc)
    done = Claim.objects.create(user=ann, task=finished, completed_at=when)
    held = Claim.objects.create(user=bob, task=open_one)
    return finished.pk, done.pk, held.pk


@pytest.mark.django_db(transaction=True)
def test_every_task_is_worth_one_point_after_the_columns(at_before):
    task_pk, _, _ = old_world(at_before)
    apps = migrate(COLUMNS)
    assert apps.get_model("dashboard", "Task").objects.get(pk=task_pk).points == 1
    assert apps.get_model("dashboard", "Task").objects.filter(points=1).count() == 3


@pytest.mark.django_db(transaction=True)
def test_a_finished_claim_is_credited_what_its_task_is_worth_now(at_before):
    task_pk, done_pk, held_pk = old_world(at_before)
    apps = migrate(COLUMNS)
    apps.get_model("dashboard", "Task").objects.filter(pk=task_pk).update(points=12)
    Claim = migrate(FILLED).get_model("dashboard", "TaskClaim")
    assert Claim.objects.get(pk=done_pk).points == 12
    assert Claim.objects.get(pk=held_pk).points is None


@pytest.mark.django_db(transaction=True)
def test_the_finish_keeps_its_time(at_before):
    _, done_pk, _ = old_world(at_before)
    Claim = migrate(AFTER).get_model("dashboard", "TaskClaim")
    assert Claim.objects.get(pk=done_pk).completed_at == datetime.datetime(
        2026, 11, 1, 9, 0, tzinfo=datetime.timezone.utc)


@pytest.mark.django_db(transaction=True)
def test_after_the_last_one_the_database_ties_points_to_the_finish(at_before):
    _, done_pk, held_pk = old_world(at_before)
    Claim = migrate(AFTER).get_model("dashboard", "TaskClaim")
    assert Claim.objects.filter(completed_at__isnull=False, points__isnull=True).count() == 0
    with pytest.raises(IntegrityError), transaction.atomic():
        Claim.objects.filter(pk=held_pk).update(completed_at=datetime.datetime(
            2026, 11, 2, tzinfo=datetime.timezone.utc))
    with pytest.raises(IntegrityError), transaction.atomic():
        Claim.objects.filter(pk=held_pk).update(points=2)


@pytest.mark.django_db(transaction=True)
def test_going_back_keeps_the_claims_and_loses_only_the_points(at_before):
    _, done_pk, held_pk = old_world(at_before)
    migrate(AFTER)
    back = migrate(BEFORE).get_model("dashboard", "TaskClaim")
    assert back.objects.filter(pk__in=[done_pk, held_pk]).count() == 2
    assert "points" not in [f.name for f in back._meta.get_fields()]
