"""A task's page has a way back to the dashboard."""

import re

import pytest
from django.utils import timezone

from dashboard.models import Task, TaskClaim

LINK = '<a class="people-back" href="/">&larr; Back to the dashboard</a>'


@pytest.mark.django_db
def test_the_task_page_links_back_to_the_dashboard_above_its_title(client, person):
    task = Task.objects.create(title="Write the report", description="d")
    client.force_login(person)
    html = client.get(f"/tasks/{task.id}/").content.decode()
    assert LINK in html
    assert html.index(LINK) < html.index('<h1 class="task-title">')


@pytest.mark.django_db
def test_an_archived_task_s_page_has_the_way_back_too(client, person):
    """A page with no buttons is where a way out matters most."""
    task = Task.objects.create(title="t", description="d", active=False)
    TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now(), points=1)
    client.force_login(person)
    html = client.get(f"/tasks/{task.id}/").content.decode()
    assert LINK in html and "volkit-task-actions" not in html


@pytest.mark.django_db
def test_it_is_the_add_people_page_s_own_link(client, editor):
    """One link, one look: the two pages write the same markup."""
    client.force_login(editor)
    people = client.get("/people/").content.decode()
    assert LINK in people
    assert len(re.findall(r"^\.people-back \{", open("dashboard/static/dashboard.css").read(), re.M)) == 1
