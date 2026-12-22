"""The JSON endpoints: the person's own layout, the nav places, and signing out."""

import pytest

from django.contrib.auth import get_user_model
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


def test_the_nav_holds_the_keys_it_always_held(client, person):
    """The nav's shape is published: the row of tools is added, nothing is
    taken away."""
    client.force_login(person)
    got = client.get("/api/nav/").json()
    assert set(got) == {"site", "places", "me", "login_url", "tools"}
    assert got["site"]["name"]
    assert got["login_url"]


def test_the_nav_holds_the_row_of_tools_and_who_is_signed_in(client, person):
    client.force_login(person)
    got = client.get("/api/nav/").json()
    assert got["tools"]
    assert got["me"]["name"] == person.email
    assert got["me"]["since"] == person.date_joined.date().isoformat()


def test_the_row_of_tools_is_not_shown_to_a_signed_out_visitor(client, db):
    assert client.get("/api/nav/").json()["tools"] == []


def test_the_name_of_the_person_is_the_name_they_signed_in_with(client, db):
    person = get_user_model().objects.create_user(username="a@example.com", email="a@example.com",
                                                   first_name="Amina", last_name="H.")
    client.force_login(person)
    got = client.get("/api/nav/").json()
    assert got["me"]["name"] == "Amina H."


def test_the_staff_of_the_app_are_given_no_volunteer_badge(client, person):
    person.is_staff = True
    person.save()
    client.force_login(person)
    assert "since" not in client.get("/api/nav/").json()["me"]


def test_the_staff_of_the_app_are_named_in_the_nav(client, person):
    """The staff are people too: they are named, with no badge of a volunteer."""
    person.is_staff = True
    person.first_name = "Amina"
    person.last_name = "H."
    person.save()
    client.force_login(person)
    got = client.get("/api/nav/").json()["me"]
    assert got["name"] == "Amina H."
    assert "since" not in got


@pytest.mark.django_db
def test_one_person_cannot_save_layouts_without_end(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("many"))

    def save(name):
        return client.put(f"/api/me/layouts/{name}/", {"layout": {}}, content_type="application/json").status_code

    assert [save(f"d{n}") for n in range(20)] == [200] * 20
    assert save("d20") == 400 and save("d0") == 200
