"""The admin said in plain words: its home in the order a person works in, a delete that
is refused saying why, the link to the late tasks opening the late tasks, and a level
check that does not say the database's own name."""
import datetime
import re

import pytest
from django.contrib import admin
from django.utils import timezone

from dashboard import models
from dashboard.adminsite import GROUPS, OTHER, grouped


@pytest.fixture
def root(client, django_user_model):
    user = django_user_model.objects.create_superuser("root", "r@example.com", "x")
    client.force_login(user)
    return user


def task(**kw):
    kw.setdefault("due_on", timezone.localdate() + datetime.timedelta(days=5))
    return models.Task.objects.create(title=kw.pop("title", "T"), description="d", **kw)


# --- The home ---

def test_every_table_of_the_admin_has_a_heading():
    """A new table lands under a heading on purpose, not under "Other tables"."""
    named = {name for _, names in GROUPS for name in names}
    assert {m._meta.model_name for m in admin.site._registry} == named


def test_the_home_reads_everyday_work_first_and_technical_last(client, root):
    page = client.get("/admin/").content.decode()
    order = [page.index(name) for name, _ in GROUPS]
    assert order == sorted(order)
    assert OTHER not in page
    work = page[page.index("Everyday work"):page.index("Rules and settings")]
    assert "Tasks" in work and "Events" in work and "Sign-in identities" not in work


def test_a_heading_with_nothing_the_person_may_open_is_left_out(client, django_user_model):
    from django.contrib.auth.models import Group
    user = django_user_model.objects.create_user("ed", password="x", is_staff=True)
    user.groups.add(Group.objects.get(name="Content editors"))
    client.force_login(user)
    page = client.get("/admin/").content.decode()
    assert "Everyday work" in page and "Rules and settings" in page
    assert "People and access" not in page and "Technical records" not in page


def test_a_table_no_heading_names_still_shows():
    app = {"app_label": "x", "app_url": "/admin/x/", "models": [{"object_name": "Stray", "name": "Strays"}]}
    assert grouped([app]) == [{"name": OTHER, "app_label": "x", "app_url": "/admin/x/",
                               "has_module_perms": True, "models": app["models"]}]


def test_one_apps_own_page_still_opens(client, root):
    assert client.get("/admin/dashboard/").status_code == 200
    assert client.get("/admin/auth/").status_code == 200


def test_staff_with_no_table_are_told_what_to_ask_for(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("s", password="x", is_staff=True))
    page = client.get("/admin/").content.decode()
    assert "Content editors" in page and 'href="/certificates/requests/"' in page
    assert "have permission to view or edit anything" not in page


# --- The late tasks ---

def test_the_homes_link_to_late_tasks_opens_only_the_late_ones(client, root):
    task(title="On time")
    late = task(title="Late one")
    models.Task.objects.filter(pk=late.pk).update(due_on=timezone.localdate() - datetime.timedelta(days=2))
    home = client.get("/admin/").content.decode()
    link = "/admin/dashboard/task/?active__exact=1&amp;deadline=past"
    assert link in home
    page = client.get(link.replace("&amp;", "&")).content.decode()
    assert "Late one" in page and "On time" not in page
    assert "On time" in client.get("/admin/dashboard/task/?deadline=coming").content.decode()


def test_the_homes_link_to_waiting_requests_leaves_out_the_rejected(client, root, django_user_model):
    cert = models.Certificate.objects.create(name="C", slug="c")
    for name, rejected in (("waits", None), ("refused", timezone.now())):
        person = django_user_model.objects.create_user(name, email=f"{name}@example.com", password="x")
        models.CertificateRequest.objects.create(user=person, certificate=cert, rejected_at=rejected)
    link = "/admin/dashboard/certificaterequest/?issued_at__isempty=1&amp;rejected_at__isempty=1"
    assert link in client.get("/admin/").content.decode()
    page = client.get(link.replace("&amp;", "&")).content.decode()
    assert "waits" in page and "refused" not in page


def test_the_homes_link_to_coming_events_leaves_out_the_past(client, root):
    now = timezone.now()
    models.Event.objects.create(title="Next webinar", starts_at=now + datetime.timedelta(days=3))
    models.Event.objects.create(title="Old webinar", starts_at=now - datetime.timedelta(days=9))
    home = client.get("/admin/").content.decode()
    link = re.search(r'href="(/admin/dashboard/event/\?active[^"]+)"', home).group(1).replace("&amp;", "&")
    answer = client.get(link)
    assert answer.status_code == 200
    page = answer.content.decode()
    assert "Next webinar" in page and "Old webinar" not in page


# --- A delete that is refused ---

def test_deleting_a_task_someone_finished_says_why(client, root, django_user_model):
    person = django_user_model.objects.create_user("p", email="p@example.com", password="x")
    taken = task(title="Taken")
    models.TaskClaim.objects.create(user=person, task=taken, completed_at=timezone.now(), points=1)
    page = client.get(f"/admin/dashboard/task/{taken.pk}/delete/").content.decode()
    assert "A task that someone took is kept" in page and "untick Active" in page
    assert "have permission" not in page
    client.post(f"/admin/dashboard/task/{taken.pk}/delete/", {"post": "yes"})
    assert models.Task.objects.filter(pk=taken.pk).exists()


def test_the_lists_delete_action_refuses_a_task_someone_took(client, root, django_user_model):
    person = django_user_model.objects.create_user("p", email="p@example.com", password="x")
    taken = task(title="Taken")
    models.TaskClaim.objects.create(user=person, task=taken)
    client.post("/admin/dashboard/task/", {
        "action": "delete_selected", "_selected_action": [taken.pk], "post": "yes"})
    assert models.Task.objects.filter(pk=taken.pk).exists()


def test_a_person_with_no_finished_work_can_be_deleted(client, root, django_user_model):
    person = django_user_model.objects.create_user("p", email="p@example.com", password="x")
    client.post(f"/admin/auth/user/{person.pk}/delete/", {"post": "yes"})
    assert not django_user_model.objects.filter(pk=person.pk).exists()


def test_deleting_a_task_nobody_took_says_nothing_extra(client, root):
    free = task(title="Free")
    page = client.get(f"/admin/dashboard/task/{free.pk}/delete/").content.decode()
    assert "A task that someone took is kept" not in page and "Are you sure" in page


def test_deleting_a_person_with_finished_work_says_why(client, root, django_user_model):
    person = django_user_model.objects.create_user("p", email="p@example.com", password="x")
    models.TaskClaim.objects.create(user=person, task=task(), completed_at=timezone.now(), points=1)
    page = client.get(f"/admin/auth/user/{person.pk}/delete/").content.decode()
    assert "has finished work on record" in page and "untick Active" in page
    assert "have permission" not in page
    client.post(f"/admin/auth/user/{person.pk}/delete/", {"post": "yes"})
    assert django_user_model.objects.filter(pk=person.pk).exists()


def test_the_add_user_page_points_at_add_people(client, root):
    page = client.get("/admin/auth/user/add/").content.decode()
    assert '<a href="/people/">Add people</a>' in page


def test_the_users_list_and_a_users_page_still_open(client, root):
    assert client.get("/admin/auth/user/").status_code == 200
    assert client.get(f"/admin/auth/user/{root.pk}/change/").status_code == 200


# --- The levels ---

@pytest.mark.django_db
@pytest.mark.parametrize("levels, said", [
    ((2, 1, 5), "Each level takes more points than the one before"),
    ((2, 3, ""), "Set Silver, Gold and Platinum together"),
])
def test_wrong_levels_are_refused_in_plain_words_only(client, root, levels, said):
    cert = models.Certificate.objects.create(name="Lv", slug="lv", silver_points=2, gold_points=3, platinum_points=5)
    answer = client.post(f"/admin/dashboard/certificate/{cert.pk}/change/", {
        "name": "Lv", "slug": "lv", "description": "", "tasks_required": 5,
        "silver_points": levels[0], "gold_points": levels[1], "platinum_points": levels[2],
        "active": "on", "order": 0})
    page = answer.content.decode()
    assert answer.status_code == 200 and said in page
    assert "certificate_levels_all_or_none_ascending" not in page and "Constraint" not in page
    cert.refresh_from_db()
    assert (cert.silver_points, cert.gold_points, cert.platinum_points) == (2, 3, 5)


@pytest.mark.django_db
def test_the_database_still_refuses_levels_that_do_not_climb():
    from django.db import IntegrityError, transaction
    with pytest.raises(IntegrityError), transaction.atomic():
        models.Certificate.objects.create(name="Bad", slug="bad", silver_points=5, gold_points=3, platinum_points=9)
