"""The staff pages link to each other from one list, and only the people who are offered them
see the links."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.template.loader import get_template

from dashboard import staffpages

PAGES = {p.url_name: p for p in staffpages.PAGES}
PATHS = {"people-progress": "/people/progress/", "task-completions": "/tasks/completions/",
         "certificate-requests": "/certificates/requests/", "people": "/people/", "deletions": "/people/deletions/"}
BACK = '<a class="people-back" href="/">&larr; Back to the dashboard</a>'


@pytest.fixture
def boss(db):
    return get_user_model().objects.create_superuser("boss", "boss@example.com", "x")


def staff_nav(html):
    found = re.search(r'<nav class="staff-nav" aria-label="Staff pages">(.*?)</nav>', html, re.S)
    assert found, "no staff nav"
    return re.findall(r'<a class="staff-nav-link" href="([^"]+)"( aria-current="page")?>([^<]+)</a>', found.group(1))


def test_the_list_is_in_the_agreed_order():
    assert [(p.label, p.url_name, p.superuser_only) for p in staffpages.PAGES] == [
        ("Volunteer numbers", "people-progress", False), ("Finished tasks", "task-completions", False),
        ("Certificate requests", "certificate-requests", False), ("Add people", "people", False),
        ("Account deletions", "deletions", True)]
    assert {p.url_name: p.path() for p in staffpages.PAGES} == PATHS


@pytest.mark.parametrize("name", list(PATHS))
def test_each_page_links_to_all_the_others_marks_itself_and_has_the_way_back(client, boss, name):
    client.force_login(boss)
    html = client.get(PATHS[name]).content.decode()
    links = staff_nav(html)
    assert [(href, label) for href, _, label in links] == [(PATHS[n], PAGES[n].label) for n in PATHS]
    current = [href for href, mark, _ in links if mark]
    assert current == [PATHS[name]]
    assert html.count(BACK) == 1 and html.index(BACK) < html.index("<h1")


def test_staff_who_are_not_superusers_are_never_offered_account_deletions(client, editor):
    client.force_login(editor)
    for name in ("people-progress", "task-completions", "certificate-requests", "people"):
        html = client.get(PATHS[name]).content.decode()
        assert "Account deletions" not in html and "/people/deletions/" not in html
        assert len(staff_nav(html)) == 4
    assert "/people/deletions/" not in client.get("/").content.decode()
    assert "Account deletions" not in [x["label"] for x in client.get("/api/nav/").json()["me"]["links"]]


def test_a_volunteer_sees_no_staff_link_anywhere(client, person):
    client.force_login(person)
    home = client.get("/").content.decode()
    assert 'class="admin-strip' not in home and "Staff pages" not in home
    assert "me" in client.get("/api/nav/").json()
    assert client.get("/api/nav/").json()["me"].get("links", []) == []
    for path in PATHS.values():
        got = client.get(path)
        assert got.status_code == 403
        html = got.content.decode()
        assert "Staff pages" not in html and "staff-nav" not in html
        for other in PATHS.values():
            assert f'href="{other}"' not in html


def test_the_home_strip_has_finished_tasks_and_add_people_beside_the_rest(client, editor):
    client.force_login(editor)
    html = client.get("/").content.decode()
    strip = html[html.index('<aside class="admin-strip'):html.index("</aside>")]
    for label, path in (("Volunteer numbers", "/people/progress/"), ("Finished tasks", "/tasks/completions/"),
                        ("Add people", "/people/")):
        assert f'<a class="admin-strip-link" href="{path}">{label}</a>' in strip
    assert "certificate request" in strip and "backup" in strip.lower()


def test_the_account_menu_links_are_absolute_and_the_count_stays(client, editor):
    client.force_login(editor)
    links = client.get("/api/nav/").json()["me"]["links"]
    assert all(x["url"].startswith("http://testserver/") for x in links)
    assert [x["label"] for x in links][:4] == [p.label for p in staffpages.PAGES[:4]]
    assert "count" in next(x for x in links if x["label"] == "Certificate requests")


@pytest.mark.parametrize("name", list(PATHS))
def test_a_page_on_the_list_must_include_the_partial(name):
    """A page added to the list without the row would be a page nobody can click to."""
    from django.urls import resolve
    view = resolve(PATHS[name]).func
    template = {"people-progress": "progress", "task-completions": "completions",
                "certificate-requests": "certificate_requests", "people": "people", "deletions": "deletions"}[name]
    source = get_template(f"dashboard/{template}.html").template.source
    assert '{% include "dashboard/_staff_nav.html" %}' in source, f"{view.__name__} lacks the staff nav"


def test_every_template_in_the_list_is_one_the_test_knows():
    assert set(PATHS) == set(PAGES)
