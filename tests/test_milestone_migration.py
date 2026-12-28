"""The migration that adds the milestones: what it writes for each kind of person, and that
going back loses only the table."""

from datetime import datetime, timezone as tz

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("dashboard", "0042_deletionrequest")]
AFTER = [("dashboard", "0043_volunteermilestone")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.fixture
def at_before():
    apps = migrate(BEFORE)
    yield apps
    migrate([("dashboard", MigrationExecutor(connection).loader.graph.leaf_nodes("dashboard")[0][1])])


def at(day):
    return datetime(2026, 1, day, 12, 0, tzinfo=tz.utc)


def make(apps):
    User = apps.get_model("auth", "User")
    Identity = apps.get_model("dashboard", "Identity")
    Task = apps.get_model("dashboard", "Task")
    TaskClaim = apps.get_model("dashboard", "TaskClaim")
    BoardClaim = apps.get_model("dashboard", "BoardClaim")

    def user(name, day):
        return User.objects.create(username=name, date_joined=at(day))

    signed = user("signed", 3)
    Identity.objects.create(user=signed, issuer="https://lt.example", sub="s1")
    both = user("both", 4)
    Identity.objects.create(user=both, issuer="https://lt.example", sub="s2")
    task = Task.objects.create(title="T")
    local = TaskClaim.objects.create(user=both, task=task)
    TaskClaim.objects.filter(pk=local.pk).update(created_at=at(20))
    board = BoardClaim.objects.create(user=both, item="board:p:task:1", title="x")
    BoardClaim.objects.filter(pk=board.pk).update(claimed_at=at(10))
    claim_only = user("claim_only", 5)
    other_claim = BoardClaim.objects.create(user=claim_only, item="board:p:task:2", title="y")
    BoardClaim.objects.filter(pk=other_claim.pk).update(claimed_at=at(12))
    user("neither", 6)
    return signed.pk, both.pk, claim_only.pk


@pytest.mark.django_db(transaction=True)
def test_each_kind_of_person_gets_what_the_prompt_says(at_before):
    signed, both, claim_only = make(at_before)
    Milestone = migrate(AFTER).get_model("dashboard", "VolunteerMilestone")
    assert Milestone.objects.count() == 3
    row = Milestone.objects.get(user_id=signed)
    assert (row.first_signed_in_at, row.first_sign_in_estimated, row.first_claimed_at) == (at(3), True, None)
    row = Milestone.objects.get(user_id=both)
    assert (row.first_signed_in_at, row.first_sign_in_estimated, row.first_claimed_at) == (at(4), True, at(10))
    row = Milestone.objects.get(user_id=claim_only)
    assert (row.first_signed_in_at, row.first_sign_in_estimated, row.first_claimed_at) == (None, False, at(12))


@pytest.mark.django_db(transaction=True)
def test_going_back_drops_the_table_and_keeps_the_people(at_before):
    make(at_before)
    migrate(AFTER)
    back = migrate(BEFORE)
    assert back.get_model("auth", "User").objects.count() == 4
    assert "VolunteerMilestone" not in [m.__name__ for m in back.get_models()]
