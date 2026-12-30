"""The boundaries, as tests.

The rules of the repo that a file can break without any test failing: where a
view lives, who may call it, where a table lives, and what a published
component may name.
"""

import importlib
import re
from pathlib import Path

from django.conf import settings
from django.test import override_settings
from django.urls import get_resolver
from rest_framework.views import APIView

from dashboard import (amplify, asks, auth, cases, certificates, events, layouts, members, nav,
                      onboarding, tasks, team)
from ghost import views as ghost_views

ROOT = Path(__file__).resolve().parents[1]
EMBED = ROOT / "dashboard" / "static" / "embed"

API_MODULES = [amplify, asks, auth, cases, certificates, events, layouts, members, nav, onboarding,
               tasks, team, ghost_views]


def routes(patterns):
    """The paths in a list of url patterns."""
    return [str(p.pattern) for p in patterns]


def served_routes():
    """Every path the project answers."""
    def walk(patterns):
        for p in patterns:
            if hasattr(p, "url_patterns"):
                yield from walk(p.url_patterns)
            else:
                yield str(p.pattern)
    return set(walk(get_resolver().url_patterns))


def test_a_module_with_views_ends_with_its_own_urls():
    """An app's API surface stays inside the app: the module holds its own paths."""
    for module in API_MODULES:
        assert hasattr(module, "urls"), f"{module.__name__} has no urls of its own"


def test_every_path_a_module_lists_is_really_served():
    """A module that lists a path the project does not serve is a broken promise."""
    served = served_routes()
    for module in API_MODULES:
        for route in routes(module.urls):
            assert route in served, f"{module.__name__} lists {route}, which is not served"


def test_every_api_view_says_who_may_call_it():
    """A view says who may call it: the default is signed in, and only a public
    one says otherwise."""
    for module in API_MODULES:
        for name, obj in vars(module).items():
            if isinstance(obj, type) and issubclass(obj, APIView) and obj is not APIView:
                assert "permission_classes" in obj.__dict__, \
                    f"{module.__name__}.{name} does not say who may call it"


def test_the_context_processors_are_modules_we_have():
    """A name that is not there breaks every page."""
    for name in settings.TEMPLATES[0]["OPTIONS"]["context_processors"]:
        if not name.startswith("dashboard."):
            continue
        module_name, _, attr = name.rpartition(".")
        module = importlib.import_module(module_name)
        assert hasattr(module, attr), f"{name} is not there"


def test_models_py_is_the_only_file_with_tables():
    """One place holds the tables: dashboard/models.py."""
    from django.apps import apps
    for model in apps.get_app_config("dashboard").get_models():
        assert model.__module__ == "dashboard.models", \
            f"{model.__name__} lives in {model.__module__}"


def comment_free(text):
    """The text without its comments."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def test_a_component_names_no_host_of_its_own():
    """A component talks to the backend it is given, in data-up. No hostname in
    the file: the same file works on every host."""
    for path in sorted(EMBED.glob("*.js")):
        left = comment_free(path.read_text())
        assert "http://" not in left and "https://" not in left, \
            f"{path.name} names a host of its own"


def test_the_files_are_served_from_the_app_in_development_only():
    """In development the stylesheet is the file in the app, so a change shows
    up without a collectstatic. In production it is the collected copy, under a
    name that says what it holds."""
    assert settings.WHITENOISE_USE_FINDERS is settings.DEBUG


def test_the_development_server_sends_the_browser_back_for_the_stylesheet(client):
    """Django's own static handler sends no cache headers, so a browser keeps
    the stylesheet it has and a changed file shows up minutes later, or not at
    all. The development server tells the browser to check again instead."""
    with override_settings(DEBUG=True, WHITENOISE_USE_FINDERS=True):
        got = client.get("/static/css/base.css")
    assert got.status_code == 200
    assert got["Cache-Control"] == "max-age=0, public"
