"""The migration that adds when the person last opened the bell: a row made
before it stays as it was and reads as never opened, so everything is unread."""

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("dashboard", "0040_identity_admin_by_setting")]
AFTER = [("dashboard", "0041_onboardingstate_notifications_seen_at")]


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
def test_an_old_row_keeps_its_steps_and_has_never_opened_the_bell(at_before):
    user = get_user_model().objects.create_user("old", "old@example.org")
    old = at_before.get_model("dashboard", "OnboardingState").objects.create(user_id=user.pk, done=["a"])
    after = migrate(AFTER).get_model("dashboard", "OnboardingState").objects.get(pk=old.pk)
    assert after.done == ["a"]
    assert after.notifications_seen_at is None


@pytest.mark.django_db(transaction=True)
def test_going_back_keeps_the_row(at_before):
    user = get_user_model().objects.create_user("back", "back@example.org")
    after = migrate(AFTER)
    pk = after.get_model("dashboard", "OnboardingState").objects.create(user_id=user.pk, done=["b"]).pk
    back = migrate(BEFORE).get_model("dashboard", "OnboardingState")
    assert back.objects.get(pk=pk).done == ["b"]
    assert "notifications_seen_at" not in [f.name for f in back._meta.get_fields()]
