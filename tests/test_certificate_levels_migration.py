"""The migration that gives a certificate levels: the certificates there are keep working
as they did, with no levels."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("dashboard", "0024_taskclaim_points_iff_done")]
AFTER = [("dashboard", "0025_certificate_levels")]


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
def test_an_old_certificate_has_no_levels_and_keeps_its_number(at_before):
    pk = at_before.get_model("dashboard", "Certificate").objects.create(
        name="Old", slug="old", tasks_required=7).pk
    after = migrate(AFTER).get_model("dashboard", "Certificate").objects.get(pk=pk)
    assert (after.tasks_required, after.silver_points, after.gold_points, after.platinum_points) == (7, None, None, None)


@pytest.mark.django_db(transaction=True)
def test_going_back_keeps_the_certificate(at_before):
    pk = migrate(AFTER).get_model("dashboard", "Certificate").objects.create(
        name="New", slug="new", silver_points=1, gold_points=2, platinum_points=3).pk
    back = migrate(BEFORE).get_model("dashboard", "Certificate")
    assert back.objects.get(pk=pk).name == "New"
    assert "silver_points" not in [f.name for f in back._meta.get_fields()]
