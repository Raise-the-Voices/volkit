"""The way to "Your data" without opening a menu: a link in the home page's heading row and
one in the footer, for a signed-in person only. The account menu keeps its own (nav.js)."""

import re

import pytest
from django.contrib.auth import get_user_model

LINK = re.compile(r'<a class="dash-data" href="/me/data/">Your data</a>')
HEAD = re.compile(r'<div class="dash-head">.*?<aside', re.S)


def make(kind):
    flags = {"volunteer": {}, "staff": {"is_staff": True},
             "superuser": {"is_staff": True, "is_superuser": True}}[kind]
    from conftest import finished_list
    return finished_list(get_user_model().objects.create_user(f"{kind}@example.com", f"{kind}@example.com", **flags))


@pytest.mark.parametrize("kind", ["volunteer", "staff", "superuser"])
def test_the_home_heading_links_to_your_data(client, db, kind):
    client.force_login(make(kind))
    html = client.get("/").content.decode()
    assert LINK.search(HEAD.search(html).group(0))


def test_the_heading_link_is_on_the_home_page_only(client, db):
    client.force_login(make("volunteer"))
    html = client.get("/d/activity/").content.decode()
    assert 'class="dash-data"' not in html


def test_signed_out_has_neither_link(client, db):
    for path in ("/", "/auth/login/"):
        html = client.get(path).content.decode()
        assert "/me/data/" not in html and "Your data" not in html
