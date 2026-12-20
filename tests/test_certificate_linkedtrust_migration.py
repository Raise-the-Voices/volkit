"""The migration that gives a request a place for its LinkedTrust claim id: the requests
there are keep it empty, and the column is the one the model names."""

import pytest
from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("dashboard", "0028_onboardingstate_tour_seen_at")]
AFTER = [("dashboard", "0029_certificaterequest_linkedtrust_claim_id")]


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
def test_an_old_request_keeps_the_claim_id_empty_and_is_otherwise_untouched(at_before):
    User = at_before.get_model(*settings.AUTH_USER_MODEL.split("."))
    ann = User.objects.create(username="ann@example.com")
    certificate = at_before.get_model("dashboard", "Certificate").objects.create(name="Old", slug="old-one")
    old = at_before.get_model("dashboard", "CertificateRequest").objects.create(
        user=ann, certificate=certificate, level="gold")
    after = migrate(AFTER).get_model("dashboard", "CertificateRequest").objects.get(pk=old.pk)
    assert after.linkedtrust_claim_id == ""
    assert (after.level, after.link, after.issued_at) == ("gold", "", None)


@pytest.mark.django_db
def test_the_claim_id_is_a_short_text_that_may_be_empty():
    from dashboard.models import CertificateRequest
    field = CertificateRequest._meta.get_field("linkedtrust_claim_id")
    assert (field.max_length, field.blank, field.default) == (64, True, "")
