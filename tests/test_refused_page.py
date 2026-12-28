"""The page a person gets when a page is not theirs to open: the site's own
chrome, one plain sentence and a way back, and nothing of what was refused."""

import pytest
from rest_framework.test import APIClient

STAFF_PAGES = ["/people/", "/certificates/requests/", "/tasks/completions/", "/people/progress/"]
SENTENCE = "This page is for the team’s editors."


@pytest.mark.parametrize("page", STAFF_PAGES)
def test_a_volunteer_is_refused_with_the_sites_own_page(client, person, page):
    client.force_login(person)
    got = client.get(page)
    assert got.status_code == 403
    assert "403.html" in [t.name for t in got.templates]
    assert "dashboard/base.html" in [t.name for t in got.templates]
    html = got.content.decode()
    # The nav and the footer are there, and the way back is the Add people page's.
    assert "<site-nav" in html and 'class="site-footer' in html
    assert '<a class="people-back" href="/">&larr; Back to the dashboard</a>' in html
    assert html.count(SENTENCE) == 1


@pytest.mark.parametrize("page,held", [
    ("/people/", ["Add people", "Emails, one per line", "<form"]),
    ("/certificates/requests/", ["Certificate requests", "Issue", "<form"]),
    ("/tasks/completions/", ["Finished tasks", "completions", "<table"]),
    ("/people/progress/", ["Took a first task", "Came back after", "Added and never signed in"]),
])
def test_the_refused_page_says_nothing_of_what_the_page_holds(client, person, page, held):
    client.force_login(person)
    html = client.get(page).content.decode()
    for words in held:
        assert words not in html, words


@pytest.mark.parametrize("page", STAFF_PAGES)
def test_the_signed_out_still_go_to_sign_in(client, db, page):
    got = client.get(page)
    assert got.status_code == 302 and got["Location"].startswith("/auth/login/")


@pytest.mark.parametrize("page", STAFF_PAGES)
def test_an_editor_still_opens_the_page(client, editor, page):
    client.force_login(editor)
    got = client.get(page)
    assert got.status_code == 200
    assert "403.html" not in [t.name for t in got.templates]


def test_a_refused_post_gets_the_same_page(client, person):
    client.force_login(person)
    got = client.post("/people/", {"emails": "x@example.org"})
    assert got.status_code == 403 and SENTENCE in got.content.decode()


def test_an_api_refusal_stays_json(person):
    client = APIClient()
    client.force_authenticate(person)
    got = client.post("/api/members/", {"email": "x@example.org"}, format="json")
    assert got.status_code == 403
    assert got["Content-Type"].startswith("application/json")
    assert "detail" in got.json()


def test_an_editor_refused_elsewhere_is_not_told_the_page_is_for_editors(admin_client):
    """The admin refuses its own staff some things; the sentence has to stay true."""
    got = admin_client.get("/admin/dashboard/pointsrule/add/")
    assert got.status_code == 403
    html = got.content.decode()
    assert SENTENCE not in html and "Your account is not allowed to do this." in html
