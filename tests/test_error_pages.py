"""The pages for an address with nothing at it and for a failure: the site's own, one
plain sentence and a way back. An address under /api/ keeps its short answer."""

import re
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.test import Client

from dashboard.errors import server_error
from dashboard.models import DeletionRequest

BACK = '<a class="people-back" href="/">&larr; Back to the home page</a>'


def broken(*args, **kwargs):
    raise RuntimeError("secret detail")


def test_a_page_that_is_not_there_is_the_sites_own(client, db):
    got = client.get("/no-such-page/")
    html = got.content.decode()
    assert got.status_code == 404
    assert "<site-nav" in html and 'class="site-footer' in html
    assert "There is no page at this address." in html and BACK in html
    assert "no-such-page" not in html


def test_it_is_the_same_signed_in(client, started):
    client.force_login(started)
    for path in ("/no-such-page/", "/tasks/999999/", "/d/nothing/"):
        got = client.get(path)
        assert got.status_code == 404 and BACK in got.content.decode(), path


def test_an_api_address_that_is_not_there_keeps_its_short_answer(client, db):
    got = client.get("/api/no-such-thing/")
    assert got.status_code == 404
    assert "<h1>Not Found</h1>" in got.content.decode() and "<site-nav" not in got.content.decode()


def test_an_api_record_that_is_not_there_stays_json(client, person):
    client.force_login(person)
    got = client.get("/api/tasks/999999/")
    assert got.status_code == 404 and got["Content-Type"] == "application/json"
    assert "detail" in got.json()


def test_a_failure_shows_the_sites_own_page_and_nothing_of_what_failed(client, db, monkeypatch):
    monkeypatch.setattr("dashboard.views.guide_url", broken)
    client.raise_request_exception = False
    got = client.get("/")
    html = got.content.decode()
    assert got.status_code == 500
    assert "Something went wrong</h1>" in html and '<a href="/">Back to the home page</a>' in html
    assert "secret detail" not in html and "RuntimeError" not in html


def test_a_failure_under_api_keeps_its_short_answer(client, person, monkeypatch):
    monkeypatch.setattr("dashboard.tasks.release_expired", broken)
    client.force_login(person)
    client.raise_request_exception = False
    got = client.get("/api/tasks/")
    assert got.status_code == 500
    assert "<h1>Server Error (500)</h1>" in got.content.decode()


def test_a_form_with_an_old_token_gets_the_sites_own_page(person):
    """The page was open while the person signed in again: its form carries another token."""
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(person)
    got = browser.post("/me/data/", {"action": "request", "confirm": "on", "typed": "secret words"})
    html = got.content.decode()
    assert got.status_code == 403
    assert "<site-nav" in html and 'class="site-footer' in html
    assert "This was not sent</h1>" in html and "Nothing was saved or changed." in html
    assert "CSRF" not in html and "secret words" not in html
    assert not DeletionRequest.objects.exists()


def test_the_failure_page_needs_no_database_and_no_static_manifest(rf, settings):
    """No `db` here, so a query would fail the test; and a storage that lists its files
    refuses a name it does not know, which may be the very thing that failed."""
    settings.STORAGES = {**settings.STORAGES, "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"}}
    got = server_error(rf.get("/"))
    assert got.status_code == 500 and b"Something went wrong" in got.content


def test_the_failure_page_takes_nothing_and_its_files_exist():
    text = (Path(__file__).resolve().parents[1] / "dashboard/templates/500.html").read_text()
    text = re.sub(r"{% comment %}.*?{% endcomment %}", "", text, flags=re.S)
    assert "{{" not in text and "{%" not in text
    files = re.findall(r'(?:href|src)="/static/([^"]+)"', text)
    assert files
    for name in files:
        assert finders.find(name), name


@pytest.mark.parametrize("page", ["404.html", "500.html"])
def test_the_error_pages_name_no_host(page):
    assert "://" not in (Path(__file__).resolve().parents[1] / "dashboard/templates" / page).read_text()
