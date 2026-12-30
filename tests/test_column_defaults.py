"""A deploy that fails after `migrate` puts the code back and leaves the new schema (deploy/ansible/playbook.yml).

The code from before does not name a column that came after it, so a column that was added and
refuses NULL needs a default in the database: a Django `default` is not in the database."""

import pytest
from django.db import migrations
from django.db.migrations.loader import MigrationLoader


def added_columns():
    """(model, field) for every column a migration of this app added to a table, as it is now."""
    loader = MigrationLoader(None)
    now = loader.project_state().models
    added = {
        (operation.model_name_lower, operation.name_lower)
        for (app, _), migration in loader.disk_migrations.items() if app == "dashboard"
        for operation in migration.operations if isinstance(operation, migrations.AddField)
    }
    for model, name in sorted(added):
        field = now[("dashboard", model)].fields.get(name) if ("dashboard", model) in now else None
        if field and not field.many_to_many:
            yield model, name, field


def test_every_added_column_takes_an_insert_that_does_not_name_it():
    bare = [f"{model}.{name}" for model, name, field in added_columns()
            if not field.null and not field.has_db_default()]
    assert not bare, f"give these a db_default, or let them be NULL: {', '.join(bare)}"


@pytest.mark.django_db
def test_the_code_from_before_can_still_write():
    """The models as they were before those columns, on the database as it is now."""
    before = MigrationLoader(None).project_state(("dashboard", "0014_drop_counts_toward_certificate")).apps
    user = before.get_model("auth", "User").objects.create(username="old@example.com")
    before.get_model("dashboard", "Identity").objects.create(user=user, issuer="https://id.example", sub="1")
    before.get_model("dashboard", "Task").objects.create(title="Old", description="Old")
    before.get_model("dashboard", "CompanyAsk").objects.create(company="Old", quote="Old")
    before.get_model("dashboard", "OnboardingState").objects.create(user=user)
