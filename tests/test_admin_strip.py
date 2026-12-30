"""The row for the people who help run the site, at the top of the home page.

The server decides who sees what: an editor gets the certificate requests, a superuser
also the way into the control dashboard, and a volunteer gets no markup for it.
"""

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from conftest import finished_list
from dashboard.models import VolunteerMilestone

STRIP = 'class="admin-strip"'


@pytest.fixture
def owner(db):
    """Someone who runs the site: a superuser, on the dashboard like anyone."""
    user = get_user_model().objects.create_user(
        username="o@example.com", email="o@example.com", is_staff=True, is_superuser=True)
    return finished_list(user)


def page(client, user, path="/"):
    client.force_login(user)
    response = client.get(path)
    assert response.status_code == 200
    return response.content.decode()


def test_a_superuser_sees_both_links(client, owner):
    body = page(client, owner)
    assert STRIP in body
    assert "You help run this site" in body
    assert 'href="/certificates/requests/">No certificate requests waiting</a>' in body
    assert 'href="/admin/">Open the control dashboard</a>' in body


def test_the_strip_is_above_the_heading_row(client, owner):
    body = page(client, owner)
    assert body.index(STRIP) < body.index('<div class="dash-head">')


def test_an_editor_who_is_not_a_superuser_sees_the_requests_only(client, editor):
    body = page(client, editor)
    assert STRIP in body
    assert 'href="/certificates/requests/">No certificate requests waiting</a>' in body
    assert "Open the control dashboard" not in body
    assert "admin-strip-open" not in body


def test_a_volunteer_sees_none(client, started):
    assert "admin-strip" not in page(client, started)


def test_it_is_on_the_home_page_only(client, owner):
    assert "admin-strip" not in page(client, owner, "/d/activity/")


def test_the_link_opens_the_admin_for_the_superuser(client, owner):
    client.force_login(owner)
    assert client.get("/admin/").status_code == 200


def test_the_editors_are_told_of_new_people_to_welcome(client, editor, started):
    assert "to welcome" not in page(client, editor)
    VolunteerMilestone.objects.update_or_create(user=started, defaults={"first_signed_in_at": timezone.now()})
    assert 'href="/people/progress/?group=new#people">1 new volunteer to welcome</a>' in page(client, editor)
    assert "to welcome" not in page(client, started)
