"""The pages: the landing page, the dashboards, and the cards on them."""

import json

from dashboard import cards
from dashboard.models import App

LIB = "https://demos.linkedtrust.us/baobab/components/"


def test_signed_out_lands_on_the_sign_in_page(client, db):
    assert "/auth/login/" in client.get("/").content.decode()
    assert client.get("/d/home/")["Location"].startswith("/auth/login/")


def test_signed_in_lands_on_the_home_dashboard(client, person):
    client.force_login(person)
    body = client.get("/").content.decode()
    assert '<h1 class="dash-title">Volunteer Dashboard</h1>' in body
    assert "<site-nav" in body


def test_dashboard_loads_scripts_only_from_apps(client, person):
    App.objects.create(slug="crm", name="CRM", app_url="https://crm.example/",
                       api_url="https://crm.example", embed_url="https://crm.example/embed/crm.js")
    client.force_login(person)
    assert client.get("/")["Content-Security-Policy"] == "script-src 'self' https://crm.example"


def test_cards_from_apps_own_scripts_and_requires(client, person, settings, tmp_path, monkeypatch):
    App.objects.create(slug="crm", name="CRM", app_url="https://crm.example/",
                       api_url="https://crm.example", embed_url="https://crm.example/embed/crm.js")
    (tmp_path / "home.json").write_text(json.dumps({"title": "Volunteer Dashboard", "cards": [
        {"id": "people", "w": 6, "title": "People", "app": "crm", "tag": "crm-people"},
        {"id": "mine", "w": 6, "title": "Mine", "tag": "acme-mine", "script": "embed/acme.js"},
        {"id": "cases", "w": 6, "title": "Cases", "template": "dashboard/cards/cases.html", "requires": "CASES_URL"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(person)
    body = client.get("/").content.decode()
    assert '<h1 class="dash-title">Volunteer Dashboard</h1>' in body
    assert '<crm-people data-app="https://crm.example/" data-up="https://crm.example"></crm-people>' in body
    assert '<acme-mine data-up="http://testserver"></acme-mine>' in body
    assert "/static/embed/acme.js" in body and "https://crm.example/embed/crm.js" in body
    assert 'data-card="cases"' not in body
    settings.CASES_URL = "https://cases.example"
    assert 'data-card="cases"' in client.get("/").content.decode()


def test_library_cards_only_from_an_app_origin(client, person, tmp_path, monkeypatch, caplog):
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "claims", "tag": "lt-claims", "script": LIB + "lt-claims.js",
         "attrs": {"data-up": "https://live.linkedtrust.us", "data-query": "elmwood"}},
        {"id": "bad", "tag": "evil-card", "script": "https://evil.example/x.js"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(person)
    assert 'data-card="claims"' not in client.get("/").content.decode()
    assert "not an app's origin" in caplog.text
    App.objects.create(slug="lib", name="Components", app_url=LIB, api_url=LIB, embed_url=LIB + "lt-claims.js")
    body = client.get("/").content.decode()
    assert '<lt-claims data-query="elmwood" data-up="https://live.linkedtrust.us"></lt-claims>' in body
    assert "evil" not in body


def test_a_cards_title_level_reaches_the_page(client, person, tmp_path, monkeypatch):
    """A card's own file says whether its title is a heading or an eyebrow."""
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "index", "w": 3, "title": "Getting started", "title_level": "eyebrow",
         "template": "dashboard/cards/cases.html"},
        {"id": "cases", "w": 6, "title": "Cases", "template": "dashboard/cards/cases.html"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(person)
    body = client.get("/").content.decode()
    assert '<span class="card-title eyebrow">Getting started</span>' in body
    assert '<span class="card-title">Cases</span>' in body


def test_a_title_level_we_do_not_know_is_logged(client, person, tmp_path, monkeypatch, caplog):
    """The card still shows; its title stays a heading."""
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "cases", "w": 6, "title": "Cases", "title_level": "shouty",
         "template": "dashboard/cards/cases.html"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(person)
    assert '<span class="card-title">Cases</span>' in client.get("/").content.decode()
    assert "title_level" in caplog.text


def test_a_card_whose_setting_does_not_exist_is_logged(client, person, tmp_path, monkeypatch, caplog):
    """A name that is not a setting is a mistake, not a card that is off."""
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "typo", "w": 6, "title": "Typo", "template": "dashboard/cards/cases.html",
         "requires": "CASES_URL"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(person)
    assert 'data-card="typo"' not in client.get("/").content.decode()
    assert "CASES_URL" in caplog.text


def test_a_card_whose_setting_is_unset_is_off_and_says_nothing(client, person, tmp_path, monkeypatch, caplog):
    """A setting that is unset means the card is off. That is not worth a warning."""
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "cases", "w": 6, "title": "Cases", "template": "dashboard/cards/cases.html",
         "requires": "VOLKIT_CASES_URL"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(person)
    assert 'data-card="cases"' not in client.get("/").content.decode()
    assert "VOLKIT_CASES_URL" not in caplog.text
