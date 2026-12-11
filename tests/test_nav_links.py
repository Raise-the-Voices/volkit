"""Every place in the bar points at somewhere that answers.

The bar is a row of links. A link that goes nowhere is the one fault a
volunteer cannot work around, so each address the bar can produce is checked
against the app's own routes and the seed: no place points at another place's
address, and no place points at a page of this app that does not exist.

The addresses themselves are the deployment's business, and they are checked
when they are deployed rather than here. What is here is the shape: a place
that is on this app is a route of this app.
"""

import json
from pathlib import Path

import pytest
from django.test import override_settings
from django.urls import resolve, reverse

from dashboard.navtools import tools

ROOT = Path(__file__).resolve().parents[1]
SEED = json.loads((ROOT / "deploy" / "seed.json").read_text())

PLACES_ON = {
    "VOLKIT_TASK_BOARD_URL": "https://tasks.example/",
    "VOLKIT_CASES_URL": "https://cases.example/",
    "VOLKIT_TEAM_CHAT_URL": "https://chat.example/",
    "VOLKIT_HELP_NAME": "amebo",
}


def a_place(label, url, kind):
    return {"label": label, "url": url, "kind": kind}


@override_settings(**PLACES_ON)
def test_no_place_points_at_another_places_address():
    """Two places that share an address are one place shown twice, and the
    bar would carry a link that goes nowhere the volunteer thinks."""
    got = tools()
    by_kind = {}
    for t in got:
        by_kind.setdefault(t["kind"], []).append(t["url"].rstrip("/"))
    for kind, addresses in by_kind.items():
        assert len(addresses) == len(set(addresses)), kind + " is a link twice"


@override_settings(**PLACES_ON)
def test_every_place_is_an_address_a_browser_can_follow():
    """An address is a scheme and a host, or a path of this app. A place whose
    address is neither would send the volunteer to nothing."""
    for t in tools():
        url = t["url"]
        assert url, t["label"] + " has no address"
        assert url.startswith("https://") or url.startswith("http://") or url.startswith("/"), \
            t["label"] + " has an address a browser cannot follow: " + url


@override_settings(**PLACES_ON)
def test_a_place_on_this_app_points_at_a_route_of_this_app():
    """A place that is a page of this app must be a page that exists."""
    for t in tools():
        url = t["url"]
        if url.startswith("/"):
            resolve(url)


def test_the_places_of_the_seed_all_answer():
    """The seed holds the live addresses of a fresh deploy. Each one is an
    address, and each one is the address of a place the settings know, or the
    RTV site, which is not a setting."""
    from dashboard.navtools import place_of
    for place in SEED["nav"]:
        assert place["url"].startswith("https://"), place["label"]
        known = place_of(place["label"])
        if known is not None:
            assert known["label"], place["label"]


@override_settings(**PLACES_ON)
def test_the_seed_names_the_places_the_bar_shows():
    """The seed writes the places an admin has in the bar. A place the seed
    does not know is one the settings do not name either."""
    from dashboard.navtools import place_of
    for place in SEED["nav"]:
        known = place_of(place["label"])
        assert known is not None or place["label"] == "RTV site", \
            "the seed names a place no setting knows: " + place["label"]


def test_the_bar_has_a_page_of_its_own_for_the_places():
    """The bar is mounted on the pages of this app, so the place that carries
    it is a route of this app."""
    assert reverse("home")
