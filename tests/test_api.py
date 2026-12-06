"""The JSON endpoints: the person's own layout, the nav places, and signing out."""

from django.test import Client

from conftest import EMBED
from dashboard.models import DashLayout, NavPlace


def test_layout_is_the_persons_own(client, person, other):
    url = "/api/me/layouts/home/"
    client.force_login(person)
    assert client.get(url).json() == {"layout": {}}
    layout = {"items": {"apps": {"x": 0, "y": 0, "w": 12}}, "hidden": []}
    assert client.put(url, {"layout": layout}, content_type="application/json", **EMBED).status_code == 200
    assert client.get(url).json() == {"layout": layout}
    client.force_login(other)
    assert client.get(url).json() == {"layout": {}}
    client.force_login(person)
    client.delete(url, **EMBED)
    assert not DashLayout.objects.exists()


def test_signed_out_is_told_to_sign_in(client, db):
    assert client.get("/api/me/layouts/home/").status_code == 401


def test_cross_origin_write_without_the_header_is_refused(person):
    c = Client(enforce_csrf_checks=True)
    c.force_login(person)
    assert c.put("/api/me/layouts/home/", {"layout": {}}, content_type="application/json").status_code == 403


def test_write_with_the_header_from_an_unlisted_origin_is_refused(person):
    c = Client(enforce_csrf_checks=True)
    c.force_login(person)
    r = c.put("/api/me/layouts/home/", {"layout": {}}, content_type="application/json",
              HTTP_X_EMBED="1", HTTP_ORIGIN="https://elsewhere.example")
    assert r.status_code == 403


def test_nav_places_for_anyone_signed_in(client, person):
    NavPlace.objects.create(label="Tasks", url="https://tasks.example/")
    NavPlace.objects.create(label="Home", url="/", order=0)
    assert client.get("/api/nav/").json()["places"] == []
    client.force_login(person)
    got = client.get("/api/nav/").json()
    assert [p["label"] for p in got["places"]] == ["Tasks", "Home"]
    assert got["places"][0]["url"] == "https://tasks.example/"


def test_sign_out_from_the_nav(client, person):
    client.force_login(person)
    assert client.get("/api/nav/").json()["me"]
    assert client.post("/api/logout/", **EMBED).status_code == 204
    assert client.get("/api/nav/").json()["me"] is None
