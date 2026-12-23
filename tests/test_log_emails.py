"""The log holds no volunteer's email: not in a line of ours, not in what another
system answers, not in a traceback."""

import io
import json
import logging
import urllib.error

import pytest
from django.conf import settings as project
from django.db import IntegrityError

from dashboard import people, team
from dashboard.logtext import NoEmailFormatter, without_emails

WHO = "o'neil+x@example.org"


@pytest.fixture
def places(settings):
    settings.VOLKIT_CRM_URL = "http://crm.example"
    settings.VOLKIT_CRM_DB = settings.VOLKIT_CRM_USER = settings.VOLKIT_CRM_KEY = "k"
    settings.VOLKIT_TASK_BOARD_URL = "http://board.example"
    settings.VOLKIT_TASK_BOARD_PROJECT = "6"
    settings.VOLKIT_TASK_BOARD_AUTH = "Bearer t"


@pytest.fixture
def console():
    """What the project's own console handler would write."""
    out = io.StringIO()
    handler = logging.StreamHandler(out)
    handler.setFormatter(NoEmailFormatter())
    root = logging.getLogger()
    root.addHandler(handler)
    yield out
    root.removeHandler(handler)


@pytest.mark.parametrize("text", [
    "refused a@example.org.", "Key (email)=(a@example.org) already exists.", '{"username": ["a@example.org"]}',
    "?email=a%40example.org&x=1", "filter=email%3A%27o%5C%27neil%40example.org%27", r'{"m": "a\u0040example.org"}',
    "'O'Neil@Example.org'"])
def test_an_address_is_taken_out_of_a_text(text):
    assert "[email]" in without_emails(text) and "example.org" not in without_emails(text).lower()


def test_a_text_with_no_address_is_left_as_it_is():
    line = "board read failed for project 'nowhere': HTTP Error 404: Not Found"
    assert without_emails(line) == line


def test_the_projects_only_handler_uses_it():
    handlers = project.LOGGING["handlers"]
    assert {h["formatter"] for h in handlers.values()} == {"no_email"}
    assert project.LOGGING["formatters"]["no_email"]["()"] == "dashboard.logtext.NoEmailFormatter"


def test_a_failed_add_names_the_place_and_the_reason_and_no_person(db, places, monkeypatch, caplog):
    """Both places quote the person back; the admin reads that, the log does not."""
    def answer(req, timeout=None):
        if "crm.example" in req.full_url:
            return io.BytesIO(json.dumps({"error": {"code": 200, "data": {
                "name": "odoo.exceptions.ValidationError", "message": f"Mary O'Neil <{WHO}> exists"}}}).encode())
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(f"no {WHO}".encode()))

    monkeypatch.setattr(people.urllib.request, "urlopen", answer)
    monkeypatch.setattr(people, "open_secret", answer)
    _, crm, board = people.add_person(WHO)
    assert WHO in crm.said and WHO in board.said
    assert "adding a person to CRM failed: the CRM answered an error (odoo.exceptions.ValidationError)" in caplog.text
    assert "adding a person to Task board failed: task board answered 400" in caplog.text
    assert "neil" not in caplog.text.lower()


def test_a_failed_account_here_does_not_log_what_the_database_quotes(db, monkeypatch, caplog):
    def full(*a, **k):
        raise IntegrityError(f"duplicate key\nDETAIL:  Key (username)=({WHO}) already exists.")
    monkeypatch.setattr(people, "_account", full)
    assert not people.ensure_account(WHO).ok
    assert "adding a person to VolKit failed: duplicate key" in caplog.text
    assert "neil" not in caplog.text


def test_an_address_in_a_urls_query_does_not_reach_the_console(settings, console):
    settings.VOLKIT_TASK_BOARD_URL = "board.example"  # no scheme: urllib quotes the whole address back
    assert team.team_for(WHO) is None
    assert "team read failed: unknown url type" in console.getvalue()
    assert "neil" not in console.getvalue()


def test_an_address_in_a_traceback_does_not_reach_the_console(console):
    try:
        raise ValueError(f"no such user {WHO}")
    except ValueError:
        logging.getLogger("any.library").exception("sign-in failed")
    said = console.getvalue()
    assert "Traceback" in said and "no such user [email]" in said and "neil" not in said
