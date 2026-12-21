"""The admin in plain words, its volunteer records, and the groups a fresh install starts with."""
import pytest
from django.contrib import admin
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command

from dashboard import models
from dashboard.apps import STARTER_GROUPS, make_starter_groups
from django.apps import apps


@pytest.mark.django_db
def test_starter_groups_hold_their_permissions():
    for name, wanted in STARTER_GROUPS.items():
        group = Group.objects.get(name=name)
        have = set(group.permissions.values_list("codename", flat=True))
        assert have == {f"{a}_{m}" for m, actions in wanted.items() for a in actions}


@pytest.mark.django_db
def test_a_group_the_admin_changed_is_not_reset():
    group = Group.objects.get(name="Content editors")
    group.permissions.clear()
    make_starter_groups(apps.get_app_config("dashboard"))
    assert group.permissions.count() == 0


@pytest.mark.django_db
def test_content_editor_sees_tasks_not_claims(client, django_user_model):
    user = django_user_model.objects.create_user("ed", password="x", is_staff=True)
    user.groups.add(Group.objects.get(name="Content editors"))
    client.force_login(user)
    page = client.get("/admin/").content.decode()
    assert "Tasks" in page and "Events" in page
    assert "Task claims" not in page and "Sign-in identities" not in page


@pytest.mark.django_db
def test_nobody_adds_a_volunteers_record_by_hand(rf, django_user_model):
    root = django_user_model.objects.create_superuser("root", "r@example.com", "x")
    request = rf.get("/admin/")
    request.user = root
    for model in (models.TaskClaim, models.BoardClaim, models.PostShare, models.CompanyAskDraft,
                  models.OnboardingState, models.DashLayout, models.Identity, models.CertificateRequest):
        assert admin.site._registry[model].has_add_permission(request) is False


@pytest.mark.django_db
def test_technical_tables_are_for_a_superuser(rf, django_user_model):
    staff = django_user_model.objects.create_user("s", password="x", is_staff=True)
    root = django_user_model.objects.create_superuser("root", "r@example.com", "x")
    for model in (models.Identity, models.DashLayout, models.OnboardingState, models.PostShare,
                  models.CompanyAskDraft):
        model_admin = admin.site._registry[model]
        request = rf.get("/admin/")
        request.user = staff
        assert model_admin.has_module_permission(request) is False
        request.user = root
        assert model_admin.has_module_permission(request) is True


def test_the_admin_has_a_name_and_plain_table_names():
    assert admin.site.site_header == "VolKit admin"
    assert models.Identity._meta.verbose_name_plural == "Sign-in identities"
