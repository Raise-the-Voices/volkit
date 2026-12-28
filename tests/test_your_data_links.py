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


@pytest.mark.parametrize("kind", ["volunteer", "staff", "superuser"])
def test_the_footer_links_to_your_data_with_every_footer_setting_unset(client, db, settings, kind):
    settings.VOLKIT_ABOUT_URL = settings.VOLKIT_PRIVACY_URL = settings.VOLKIT_FEEDBACK_URL = ""
    client.force_login(make(kind))
    for path in ("/", "/d/activity/"):
        html = client.get(path).content.decode()
        footer = html[html.index('<footer class="site-footer page">'):]
        assert re.search(r'<nav class="footer-places" aria-label="About this site">.*?'
                         r'<a class="footer-place" href="http://testserver/me/data/">Your data</a>', footer, re.S)


def test_the_footer_link_is_in_the_same_tab_and_on_a_page_that_is_not_there(client, db):
    client.force_login(make("volunteer"))
    html = client.get("/no-such-page/").content.decode()
    assert 'href="http://testserver/me/data/">Your data</a>' in html and 'target=' not in re.search(
        r'<a class="footer-place" href="http://testserver/me/data/"[^>]*>', html).group(0)


def test_a_refused_page_still_draws_its_footer(client, db):
    client.force_login(get_user_model().objects.create_user("v@example.com", "v@example.com"))
    got = client.get("/people/")
    assert got.status_code == 403 and "Your data" in got.content.decode()


def test_the_500_page_stays_on_its_own():
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "dashboard" / "templates" / "500.html").read_text()
    assert "{% include" not in text and "{% extends" not in text and "footer_data" not in text
