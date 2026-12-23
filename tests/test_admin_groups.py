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


from dashboard.adminforms import ListField


def test_a_list_is_typed_as_text_and_kept_as_a_list():
    labels = ListField(separator=",")
    assert labels.clean("cases,  news,, cases ") == ["cases", "news"]
    assert labels.prepare_value(["cases", "news"]) == "cases, news"
    sentences = ListField(separator="\n")
    assert sentences.clean("Paid $5,000 in 2024\n\nSecond fact") == ["Paid $5,000 in 2024", "Second fact"]
    assert labels.clean("") == []


@pytest.mark.django_db
def test_the_task_form_takes_tags_and_holds_the_models_limits():
    import datetime
    from dashboard.admin import TaskForm
    due = (datetime.date.today() + datetime.timedelta(days=3)).isoformat()
    base = {"title": "T", "description": "d", "team": "", "minutes": 30, "capacity": 1, "points": 1,
            "due_on": due, "order": 0, "active": "on"}
    good = TaskForm({**base, "tags": "cases, news"})
    assert good.is_valid(), good.errors
    assert good.cleaned_data["tags"] == ["cases", "news"]
    too_many = TaskForm({**base, "tags": "a,b,c,d,e,f"})
    assert not too_many.is_valid()


from dashboard.admin import csv_cell


def test_a_cell_that_starts_like_a_formula_is_made_plain():
    assert csv_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert csv_cell("+1") == "'+1" and csv_cell("@x") == "'@x"
    assert csv_cell("Ana") == "Ana" and csv_cell(None) == ""


@pytest.mark.django_db
def test_certificate_requests_download_as_csv(client, django_user_model):
    root = django_user_model.objects.create_superuser("root", "r@example.com", "x")
    person = django_user_model.objects.create_user("p", email="p@example.com", password="x")
    cert = models.Certificate.objects.create(name="Case Advocate", slug="ca-test")
    asked = models.CertificateRequest.objects.create(user=person, certificate=cert)
    client.force_login(root)
    answer = client.post("/admin/dashboard/certificaterequest/", {
        "action": "export", "_selected_action": [asked.pk]})
    assert answer["Content-Type"].startswith("text/csv")
    body = answer.content.decode()
    assert "p@example.com" in body and "Case Advocate" in body


@pytest.mark.django_db
def test_the_admin_lists_open_without_error(client, django_user_model):
    root = django_user_model.objects.create_superuser("root", "r@example.com", "x")
    client.force_login(root)
    for name in ("task", "taskclaim", "certificaterequest", "boardclaim", "companyask", "shareablepost"):
        assert client.get(f"/admin/dashboard/{name}/").status_code == 200, name
        assert client.get(f"/admin/dashboard/{name}/?q=a").status_code == 200, name


@pytest.mark.django_db
def test_the_admin_home_says_what_needs_a_person(client, django_user_model):
    root = django_user_model.objects.create_superuser("root", "r@example.com", "x")
    client.force_login(root)
    page = client.get("/admin/").content.decode()
    assert "Certificate requests waiting" in page and "Tasks past their day" in page
    assert "Connected places" in page and "Task board</th><td>Not set up" in page


@pytest.mark.django_db
def test_connected_places_are_for_a_superuser_and_lines_follow_permission(client, django_user_model):
    staff = django_user_model.objects.create_user("rev", password="x", is_staff=True)
    staff.groups.add(Group.objects.get(name="Certificate reviewers"))
    client.force_login(staff)
    page = client.get("/admin/").content.decode()
    assert "Certificate requests waiting" in page
    assert "Tasks past their day" not in page and "Connected places" not in page


@pytest.mark.django_db
def test_the_requests_list_opens_with_a_request_waiting(client, django_user_model):
    """The empty list draws no row, so it never ran the row's own link: a waiting
    request is what the list is opened for, and it has to open with one in it."""
    root = django_user_model.objects.create_superuser("root", "r@example.com", "x")
    person = django_user_model.objects.create_user("p", email="p@example.com", password="x")
    cert = models.Certificate.objects.create(name="Case Advocate", slug="ca-waiting")
    models.CertificateRequest.objects.create(user=person, certificate=cert)
    client.force_login(root)
    # The address the admin's own home gives for "Certificate requests waiting".
    answer = client.get("/admin/dashboard/certificaterequest/?issued_at__isempty=1")
    assert answer.status_code == 200
    assert '<a href="/certificates/requests/">Review and issue</a>' in answer.content.decode()
