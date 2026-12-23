"""Case Advocate starts with its levels (Silver 2, Gold 3, Platinum 5), and the admin's own
numbers are never overwritten."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("dashboard", "0029_certificaterequest_linkedtrust_claim_id")]
AFTER = [("dashboard", "0030_case_advocate_levels")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.fixture
def at_before():
    apps = migrate(BEFORE)
    yield apps
    migrate([("dashboard", MigrationExecutor(connection).loader.graph.leaf_nodes("dashboard")[0][1])])


def numbers(row):
    return (row.silver_points, row.gold_points, row.platinum_points)


@pytest.mark.django_db(transaction=True)
def test_case_advocate_gets_its_levels_and_keeps_its_name(at_before):
    Certificate = at_before.get_model("dashboard", "Certificate")
    Certificate.objects.update_or_create(slug="case-advocate", defaults={"name": "Case Advocate"})
    row = migrate(AFTER).get_model("dashboard", "Certificate").objects.get(slug="case-advocate")
    assert numbers(row) == (2, 3, 5) and row.name == "Case Advocate"


@pytest.mark.django_db(transaction=True)
def test_numbers_the_admin_wrote_are_not_touched(at_before):
    Certificate = at_before.get_model("dashboard", "Certificate")
    Certificate.objects.update_or_create(slug="case-advocate", defaults={
        "name": "Case Advocate", "silver_points": 10, "gold_points": 20, "platinum_points": 40})
    row = migrate(AFTER).get_model("dashboard", "Certificate").objects.get(slug="case-advocate")
    assert numbers(row) == (10, 20, 40)


@pytest.mark.django_db(transaction=True)
def test_no_row_is_made_and_another_certificate_is_left_alone(at_before):
    Certificate = at_before.get_model("dashboard", "Certificate")
    Certificate.objects.filter(slug="case-advocate").delete()
    Certificate.objects.create(name="Other", slug="other", tasks_required=3)
    after = migrate(AFTER).get_model("dashboard", "Certificate")
    assert not after.objects.filter(slug="case-advocate").exists()
    assert numbers(after.objects.get(slug="other")) == (None, None, None)


@pytest.mark.django_db(transaction=True)
def test_going_back_takes_back_only_its_own_numbers(at_before):
    Certificate = at_before.get_model("dashboard", "Certificate")
    Certificate.objects.update_or_create(slug="case-advocate", defaults={"name": "Case Advocate"})
    migrate(AFTER)
    assert numbers(migrate(BEFORE).get_model("dashboard", "Certificate").objects.get(slug="case-advocate")) \
        == (None, None, None)
    Certificate.objects.filter(slug="case-advocate").update(silver_points=7, gold_points=8, platinum_points=9)
    migrate(AFTER)
    Certificate.objects.filter(slug="case-advocate").update(silver_points=7, gold_points=8, platinum_points=9)
    assert numbers(migrate(BEFORE).get_model("dashboard", "Certificate").objects.get(slug="case-advocate")) == (7, 8, 9)
