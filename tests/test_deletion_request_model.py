"""The table of waiting deletion requests: one per person, gone with the account, read only
in the admin, and the migration that makes it."""

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection
from django.db.migrations.executor import MigrationExecutor

from dashboard.adminsite import GROUPS
from dashboard.models import DeletionRequest

BEFORE = [("dashboard", "0041_onboardingstate_notifications_seen_at")]
AFTER = [("dashboard", "0042_deletionrequest")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.fixture
def at_before():
    migrate(BEFORE)
    yield
    migrate([("dashboard", MigrationExecutor(connection).loader.graph.leaf_nodes("dashboard")[0][1])])


@pytest.mark.django_db(transaction=True)
def test_the_migration_adds_the_table_and_going_back_drops_it(at_before):
    user = get_user_model().objects.create_user("m", "m@example.org")
    model = migrate(AFTER).get_model("dashboard", "DeletionRequest")
    row = model.objects.create(user_id=user.pk)
    assert row.withdraw_claims is False and row.requested_at is not None
    migrate(BEFORE)
    assert "dashboard_deletionrequest" not in connection.introspection.table_names()


def test_a_person_has_at_most_one_request(person):
    DeletionRequest.objects.create(user=person)
    with pytest.raises(IntegrityError):
        DeletionRequest.objects.create(user=person)


def test_deleting_the_account_removes_the_request(person):
    DeletionRequest.objects.create(user=person)
    person.delete()
    assert not DeletionRequest.objects.exists()


def test_the_admin_page_is_read_only_and_for_a_superuser(rf, person, django_user_model):
    staff = django_user_model.objects.create_user("s", password="x", is_staff=True)
    root = django_user_model.objects.create_superuser("root", "r@example.com", "x")
    page = admin.site._registry[DeletionRequest]
    request = rf.get("/admin/")
    request.user = root
    assert page.has_module_permission(request) and not page.has_add_permission(request)
    assert not page.has_change_permission(request)
    request.user = staff
    assert not page.has_module_permission(request)


def test_it_is_listed_under_people_and_access():
    assert "deletionrequest" in dict(GROUPS)["People and access"]
