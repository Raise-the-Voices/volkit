"""A card of an app names a second component file of that app by a relative path.

The path is resolved against the app's own address. Nothing else is accepted:
an absolute URL, a host, a "..", a query, or a result on another origin. A card
that cannot be used is left out and the reason is logged.
"""

import json

import pytest
from django.conf import settings

from dashboard import cards
from dashboard.models import App

ORIGIN = "https://cases.example"


@pytest.fixture
def cases_app(db):
    return App.objects.create(
        slug="cases", name="Cases", app_url=ORIGIN + "/", api_url=ORIGIN + "/",
        embed_url=ORIGIN + "/embed/activity.js")


def _page(client, started, tmp_path, monkeypatch, card):
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [card]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    return client.get("/")


def _card(script):
    return {"id": "mine", "w": 12, "title": "Mine", "tag": "rtv-my-cases", "app": "cases", "script": script}


def test_a_relative_path_is_loaded_from_the_app_with_its_up_and_app(client, started, tmp_path, monkeypatch, cases_app):
    response = _page(client, started, tmp_path, monkeypatch, _card("embed/my-cases.js"))
    body = response.content.decode()
    assert f'src="{ORIGIN}/embed/my-cases.js"' in body
    assert f'<rtv-my-cases data-app="{ORIGIN}/" data-up="{ORIGIN}/"></rtv-my-cases>' in body
    assert ORIGIN in response["Content-Security-Policy"]


def test_an_app_with_no_script_still_loads_its_embed_url(client, started, tmp_path, monkeypatch, cases_app):
    card = _card("x")
    del card["script"]
    body = _page(client, started, tmp_path, monkeypatch, card).content.decode()
    assert f'src="{ORIGIN}/embed/activity.js"' in body
    assert "my-cases.js" not in body


@pytest.mark.parametrize("script", [
    "../embed/my-cases.js",
    "embed/../my-cases.js",
    "embed/%2e%2e/my-cases.js",
    "https://cases.example/embed/my-cases.js",
    "https://evil.example/x.js",
    "//evil.example/x.js",
    "\\\\evil.example\\x.js",
    "javascript:alert(1)",
    "embed/my-cases.js?v=1",
    "embed/my-cases.js#x",
    "",
])
def test_a_script_that_is_not_a_relative_path_leaves_the_card_off(
        client, started, tmp_path, monkeypatch, cases_app, caplog, script):
    body = _page(client, started, tmp_path, monkeypatch, _card(script)).content.decode()
    assert 'data-card="mine"' in body and "Not set up on this site yet." in body
    assert "evil" not in body and "my-cases.js" not in body and "<rtv-my-cases" not in body
    assert "card 'mine' is off" in caplog.text


def test_a_result_on_another_origin_leaves_the_card_off(client, started, tmp_path, monkeypatch, caplog, db):
    # An app row whose address is not the origin of its component file: the
    # page's script policy would not allow the result.
    App.objects.create(slug="cases", name="Cases", app_url=ORIGIN + "/", api_url=ORIGIN + "/",
                       embed_url="https://other.example/embed/activity.js")
    body = _page(client, started, tmp_path, monkeypatch, _card("embed/my-cases.js")).content.decode()
    assert 'data-card="mine"' in body
    assert "no component file under Apps" in caplog.text


def test_an_app_that_is_not_added_leaves_the_card_saying_so(client, started, tmp_path, monkeypatch, caplog, db):
    body = _page(client, started, tmp_path, monkeypatch, _card("embed/my-cases.js")).content.decode()
    assert 'data-card="mine"' in body and "Not set up on this site yet." in body
    assert "<rtv-my-cases" not in body
    assert "no app 'cases'" in caplog.text


def test_a_script_with_no_app_is_as_before(client, started, tmp_path, monkeypatch, cases_app):
    card = {"id": "mine", "w": 12, "title": "Mine", "tag": "rtv-my-cases", "script": ORIGIN + "/embed/activity.js"}
    body = _page(client, started, tmp_path, monkeypatch, card).content.decode()
    assert f'src="{ORIGIN}/embed/activity.js"' in body


def test_the_home_dashboard_shows_the_cases_you_follow_card(client, started, cases_app):
    client.force_login(started)
    response = client.get("/")
    body = response.content.decode()
    assert f'<rtv-my-cases data-app="{ORIGIN}/" data-up="{ORIGIN}/"></rtv-my-cases>' in body
    assert f'src="{ORIGIN}/embed/my-cases.js"' in body
    assert 'data-card="my-cases"' in body
    assert body.index('data-card="my-cases"') < body.index("rtv-my-cases data-app")


def test_the_home_dashboard_leaves_the_card_out_without_the_cases_app(client, started, db):
    client.force_login(started)
    body = client.get("/").content.decode()
    assert "rtv-my-cases" not in body


def test_another_apps_card_carries_the_line_for_when_it_hides(client, started, tmp_path, monkeypatch, cases_app):
    body = _page(client, started, tmp_path, monkeypatch, _card("embed/my-cases.js")).content.decode()
    assert "</rtv-my-cases>" in body and 'class="source-note source-down app-down"' in body
    css = (settings.BASE_DIR / "dashboard" / "static" / "dashboard.css").read_text()
    assert "[hidden] + .app-down, :not(:defined) + .app-down { display: block; }" in css
