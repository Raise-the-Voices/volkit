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
