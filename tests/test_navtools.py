"""The nav bar's second row: the places a volunteer goes to.

The row is built from what is configured: a setting, or the guide the
onboarding list names. A place that is not set is left out, and a place the row
already shows is not said twice.
"""

from pathlib import Path

import pytest
from django.test import override_settings

from dashboard.navtools import place_url, row, tools
from dashboard.onboarding import onboarding_list

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"


def test_a_place_at_the_root_of_a_site_gets_its_slash():
    assert place_url("https://tasks.example") == "https://tasks.example/"
    assert place_url("https://help.example/onboarding/") == "https://help.example/onboarding/"
    assert place_url("") == ""


def test_a_tool_with_no_place_is_left_out():
    """An unset setting means off, never an error. The guide is not a setting:
    the onboarding list names it, so it is always there."""
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = tools()
    assert [t["label"] for t in got] == ["Onboarding guide"]


def test_the_tools_are_the_places_that_are_set():
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/board",
                           VOLKIT_CASES_URL="https://cases.example",
                           VOLKIT_TEAM_CHAT_URL="https://chat.example/sudan",
                           VOLKIT_HELP_NAME="amebo"):
        got = tools()
    assert [t["label"] for t in got] == ["Task board", "Cases", "Onboarding guide",
                                         "Team chat", "amebo"]
    assert got[0]["url"] == "https://tasks.example/board"
    assert got[1]["url"] == "https://cases.example/"
    assert got[3]["url"] == "https://chat.example/sudan"


def test_the_guide_is_the_one_the_onboarding_list_names():
    _, guide = onboarding_list()
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = tools()
    assert [t["label"] for t in got] == ["Onboarding guide"]
    assert got[0]["url"] == guide


def test_a_place_the_row_already_shows_is_not_said_twice():
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/",
                           VOLKIT_CASES_URL="", VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row([{"label": "Tasks", "url": "https://tasks.example/"}])
    assert [t["label"] for t in got] == ["Task board", "Onboarding guide"]


def test_a_place_the_row_does_not_show_is_added():
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row([{"label": "RTV site", "url": "https://raisethevoices.org/"}])
    assert got[-1] == {"label": "RTV site", "url": "https://raisethevoices.org/"}


def test_the_same_place_is_one_link_whether_or_not_it_carries_a_slash():
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example",
                           VOLKIT_CASES_URL="", VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row([{"label": "Tasks", "url": "https://tasks.example/"}])
    assert [t["label"] for t in got] == ["Task board", "Onboarding guide"]


def test_a_place_with_no_name_is_left_out():
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row([{"label": "", "url": "https://raisethevoices.org/"}])
    assert [t["label"] for t in got] == ["Onboarding guide"]


def test_the_component_holds_the_places_in_their_own_row():
    """The bar is two rows: the name and the account on the first, the places
    on the second, under a rule."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "'bn-bar'" in js
    assert "'bn-top'" in js
    assert "'bn-tools'" in js
    assert "bar.appendChild(tools)" in js, "the places are not under the name"
    assert "top.appendChild(this.wordmark" in js, "the name is not in the top row"


def test_the_places_are_pills_with_a_mark_of_their_own():
    """A row of pills, each with a disc of its own colour in front of it: the
    place is told apart from the others at a glance."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "'bn-tool'" in js
    assert "'bn-mark " in js
    assert "aria-hidden" in js, "the mark is read out as a word"


def test_the_places_go_behind_a_button_on_a_narrow_screen():
    """The bar is one row on every screen. On a narrow one the places would not
    fit in it, so a button opens them under the bar."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "'bn-burger'" in js
    assert "aria-controls" in js, "the button does not say which places it opens"
    assert "bn-open" in js, "the places do not open"
    assert "max-width: 900px" in js, "the places do not go behind the button until they have to"
