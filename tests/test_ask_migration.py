"""The migration that adds where, why and when to an ask: an ask written
before it stays as it was, and going back loses only the three fields."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("dashboard", "0014_drop_counts_toward_certificate")]
AFTER = [("dashboard", "0015_ask_region_reason_checked")]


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
def test_an_old_ask_keeps_its_words_and_has_the_new_fields_empty(at_before):
    old = at_before.get_model("dashboard", "CompanyAsk").objects.create(
        company="A company", quote="A quote.", facts=["one"])
    after = migrate(AFTER).get_model("dashboard", "CompanyAsk").objects.get(pk=old.pk)
    assert (after.company, after.quote, after.facts) == ("A company", "A quote.", ["one"])
    assert (after.region, after.reason, after.facts_checked_on) == ("", "", None)


@pytest.mark.django_db(transaction=True)
def test_going_back_keeps_the_ask(at_before):
    after = migrate(AFTER)
    pk = after.get_model("dashboard", "CompanyAsk").objects.create(
        company="A company", quote="A quote.", region="Port Sudan").pk
    back = migrate(BEFORE).get_model("dashboard", "CompanyAsk")
    assert back.objects.get(pk=pk).company == "A company"
    assert "region" not in [f.name for f in back._meta.get_fields()]
