"""The migration that gives a request a level: the requests there are keep level "" and
the one-ask rule now includes the level."""

import pytest
from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("dashboard", "0025_certificate_levels")]
AFTER = [("dashboard", "0026_certificaterequest_level")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.fixture
def at_before():
    apps = migrate(BEFORE)
    yield apps
    migrate([("dashboard", MigrationExecutor(connection).loader.graph.leaf_nodes("dashboard")[0][1])])


def old_request(apps):
    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    ann = User.objects.create(username="ann@example.com")
    certificate = apps.get_model("dashboard", "Certificate").objects.create(name="Old", slug="old-one")
    return apps.get_model("dashboard", "CertificateRequest").objects.create(user=ann, certificate=certificate), ann, certificate


@pytest.mark.django_db(transaction=True)
def test_an_old_request_keeps_level_empty(at_before):
    old, _, _ = old_request(at_before)
    after = migrate(AFTER).get_model("dashboard", "CertificateRequest").objects.get(pk=old.pk)
    assert after.level == ""


@pytest.mark.django_db(transaction=True)
def test_after_it_one_ask_per_level(at_before):
    old, ann, certificate = old_request(at_before)
    Request = migrate(AFTER).get_model("dashboard", "CertificateRequest")
    Request.objects.create(user_id=ann.pk, certificate_id=certificate.pk, level="silver")
    with pytest.raises(IntegrityError), transaction.atomic():
        Request.objects.create(user_id=ann.pk, certificate_id=certificate.pk, level="silver")
    with pytest.raises(IntegrityError), transaction.atomic():
        Request.objects.create(user_id=ann.pk, certificate_id=certificate.pk)


@pytest.mark.django_db(transaction=True)
def test_going_back_keeps_the_request(at_before):
    old, ann, certificate = old_request(at_before)
    migrate(AFTER)
    back = migrate(BEFORE).get_model("dashboard", "CertificateRequest")
    assert back.objects.get(pk=old.pk).user_id == ann.pk


@pytest.mark.django_db(transaction=True)
def test_the_issued_rule_still_holds_with_a_level(at_before):
    old, ann, certificate = old_request(at_before)
    Request = migrate(AFTER).get_model("dashboard", "CertificateRequest")
    with pytest.raises(IntegrityError), transaction.atomic():
        Request.objects.filter(pk=old.pk).update(link="https://certs.example/x")
