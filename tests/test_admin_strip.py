"""The way into the control dashboard, at the top of the home page.

The server decides who sees it: it is in the page for a superuser only, so an
editor and a volunteer get no markup for it.
"""

import pytest
from django.contrib.auth import get_user_model

from conftest import finished_list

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


def test_a_superuser_sees_the_button_and_what_it_is_for(client, owner):
    body = page(client, owner)
    assert STRIP in body
    assert 'href="/admin/">Open the control dashboard</a>' in body
    assert "you add and change what volunteers see here" in body


def test_the_strip_is_above_the_heading_row(client, owner):
    body = page(client, owner)
    assert body.index(STRIP) < body.index('<div class="dash-head">')


def test_an_editor_who_is_not_a_superuser_sees_none(client, editor):
    assert "admin-strip" not in page(client, editor)


def test_a_volunteer_sees_none(client, started):
    assert "admin-strip" not in page(client, started)


def test_it_is_on_the_home_page_only(client, owner):
    assert "admin-strip" not in page(client, owner, "/d/activity/")


def test_the_button_opens_the_admin_for_the_superuser(client, owner):
    client.force_login(owner)
    assert client.get("/admin/").status_code == 200
