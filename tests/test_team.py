"""The "Your team" section: the card on the page, the read behind it, and the
component that fills it.

The component is JavaScript, so its own rules are checked by a Node test that
runs the real file on a small DOM: tests/team_component.test.mjs. The test
below runs it, so one command checks the whole thing.
"""

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

import pytest
from django.core.cache import cache
from django.test import override_settings

from dashboard import team
from dashboard.session import EMAIL_VERIFIED
from sources import page_css

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
HOME = ROOT / "dashboards" / "home.json"
TEAM_JS = STATIC / "team.js"
TEAM_TEMPLATE = ROOT / "dashboard" / "templates" / "dashboard" / "team.html"


def verified(client):
    """The sign-in said the person's email is verified."""
    session = client.session
    session[EMAIL_VERIFIED] = True
    session.save()


@pytest.fixture(scope="module")
def component_tests():
    """The Node test of the component, run once."""
    result = subprocess.run(
        ["node", "--test", "tests/team_component.test.mjs"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if result.returncode != 0:
        pytest.fail("the component's own tests failed:\n" + result.stdout + result.stderr)


# --- the read ---------------------------------------------------------------

A_TEAM = {
    "team": {
        "name": "Sudan",
        "slug": "sudan",
        "members": [
            {"name": "Golda", "role_name": "Product Owner", "initials": "G",
             "is_owner": True, "is_you": True},
            {"name": "Muthoni", "role_name": "UX", "initials": "M",
             "is_owner": False, "is_you": False},
        ],
    },
}


def answer(data):
    """The task board's answer, as the read gets it."""
    return mock.patch.object(team, "_fetch", return_value=data)


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_team_is_the_project_the_person_is_in():
    with answer(A_TEAM):
        rows = team.team_for("golda@example.com")
    assert rows["name"] == "Sudan"
    assert rows["slug"] == "sudan"
    assert len(rows["members"]) == 2


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_members_keep_their_names_and_their_roles():
    with answer(A_TEAM):
        rows = team.team_for("golda@example.com")
    people = {one["name"]: one for one in rows["members"]}
    assert people["Golda"]["role_name"] == "Product Owner"
    assert people["Muthoni"]["role_name"] == "UX"
    assert people["Golda"]["initials"] == "G"


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_person_reading_the_card_is_marked():
    with answer(A_TEAM):
        rows = team.team_for("golda@example.com")
    people = {one["name"]: one for one in rows["members"]}
    assert people["Golda"]["is_you"] is True
    assert people["Muthoni"]["is_you"] is False


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_only_the_safe_fields_of_a_member_are_kept():
    """A field the task board sends that was not expected is dropped, not
    passed on."""
    sent = {
        "team": {
            "name": "Sudan",
            "slug": "sudan",
            "members": [{"name": "Golda", "role_name": "UX", "initials": "G",
                         "is_owner": False, "is_you": False,
                         "email": "golda@example.com", "user": 7,
                         "color": "#ff0000"}],
        },
    }
    with answer(sent):
        rows = team.team_for("golda@example.com")
    member = rows["members"][0]
    assert set(member) == {"name", "role_name", "initials", "is_owner", "is_you"}
    assert "email" not in member
    assert "color" not in member


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_call_is_kept():
    """The team's next call, as the task board says it: the time it meets at,
    and the date that falls on."""
    sent = {
        "team": {
            "name": "Sudan",
            "slug": "sudan",
            "members": [{"name": "Golda", "role_name": "UX", "initials": "G",
                         "is_owner": False, "is_you": False}],
            "next_call": {"weekday": "thu", "time": "18:00"},
        },
    }
    with answer(sent):
        rows = team.team_for("golda@example.com")
    assert rows["next_call"]["time"] == "18:00"
    # The date is worked out from the schedule and the clock, so it is said
    # here as a date and not as a day of the week.
    assert rows["next_call"]["date"] == team._occurrence(
        {"weekday": "thu", "time": "18:00"},
        datetime.now(timezone.utc))["date"]


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_only_the_schedule_of_the_call_is_kept():
    """A field the task board sends that was not expected is dropped."""
    sent = {
        "team": {
            "name": "Sudan",
            "slug": "sudan",
            "members": [{"name": "Golda", "role_name": "UX", "initials": "G",
                         "is_owner": False, "is_you": False}],
            "next_call": {"weekday": "thu", "time": "18:00",
                          "attendees": ["a@example.com"]},
        },
    }
    with answer(sent):
        rows = team.team_for("golda@example.com")
    assert set(rows["next_call"]) == {"date", "time", "today"}


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_a_call_with_no_schedule_is_no_call():
    """Nothing to say is nothing to show."""
    sent = {
        "team": {
            "name": "Sudan",
            "slug": "sudan",
            "members": [{"name": "Golda", "role_name": "UX", "initials": "G",
                         "is_owner": False, "is_you": False}],
            "next_call": {"at": "2026-03-05T14:00:00Z"},
        },
    }
    with answer(sent):
        rows = team.team_for("golda@example.com")
    assert rows["next_call"] is None


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_a_team_with_no_call_has_no_call():
    with answer(A_TEAM):
        rows = team.team_for("golda@example.com")
    assert rows["next_call"] is None


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_a_person_with_no_team_has_no_card():
    """A person in no project: the card is not on the page for them."""
    with answer({"team": None}):
        assert team.team_for("nobody@example.com") is None


def test_the_read_does_not_happen_when_the_task_board_is_not_set(settings):
    """An unset setting means the card is off, not an error."""
    settings.VOLKIT_TASK_BOARD_URL = ""
    with mock.patch.object(team, "_fetch") as fetch:
        assert team.team_for("golda@example.com") is None
    fetch.assert_not_called()


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_a_task_board_that_is_down_gives_no_card():
    """Every failure is the same to a started: the card is not there."""
    with mock.patch.object(team, "_fetch", side_effect=OSError("down")):
        assert team.team_for("golda@example.com") is None


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_an_answer_that_cannot_be_read_gives_no_card():
    with answer("not an object"):
        assert team.team_for("golda@example.com") is None


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_an_answer_of_the_wrong_shape_gives_no_card():
    with answer({"team": {"name": "Sudan"}}):
        assert team.team_for("golda@example.com") is None


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_a_team_with_nobody_in_it_gives_no_card():
    with answer({"team": {"name": "Sudan", "slug": "sudan", "members": []}}):
        assert team.team_for("golda@example.com") is None


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_a_membership_with_nobody_behind_it_is_left_out():
    """An invitation that was never accepted has no name to show."""
    sent = {
        "team": {
            "name": "Sudan",
            "slug": "sudan",
            "members": [{"name": "", "role_name": "UX", "initials": "",
                         "is_owner": False, "is_you": False},
                        {"name": "Golda", "role_name": "UX", "initials": "G",
                         "is_owner": False, "is_you": False}],
        },
    }
    with answer(sent):
        rows = team.team_for("golda@example.com")
    assert [one["name"] for one in rows["members"]] == ["Golda"]


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_answer_is_cached_per_person(settings):
    """Two people are on two teams: the answer for one is not the answer for
    the other."""
    settings.VOLKIT_TASK_BOARD_URL = "https://tasks.example"
    settings.CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    }
    from django.core.cache import cache
    cache.clear()
    with answer(A_TEAM):
        first = team.team_for("golda@example.com")
    with answer({"team": {"name": "Gaza", "slug": "gaza",
                          "members": [{"name": "Nadia", "role_name": "UX",
                                       "initials": "N", "is_owner": False,
                                       "is_you": False}]}}):
        second = team.team_for("nadia@example.com")
    assert first["name"] == "Sudan"
    assert second["name"] == "Gaza"


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_date_of_the_call_is_not_held_in_the_cache(settings):
    """A date goes by. The roster is cached, the date is not: a card that has
    been open since yesterday names tomorrow's call and not yesterday's.

    The board is asked once: the roster has not changed, only the clock has."""
    settings.VOLKIT_TASK_BOARD_URL = "https://tasks.example"
    settings.CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    }
    from django.core.cache import cache
    cache.clear()
    sent = {
        "team": {
            "name": "Sudan",
            "slug": "sudan",
            "members": [{"name": "Golda", "role_name": "UX", "initials": "G",
                         "is_owner": False, "is_you": False}],
            "next_call": {"weekday": "thu", "time": "18:00"},
        },
    }
    # Friday the 11th of December: the Thursday to come is the 17th.
    with answer(sent) as fetch:
        first = team.team_for("golda@example.com",
                              now=datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc))
    # The same Thursday, after the call has gone by: the next one is a week
    # later, and the board is not asked again.
    with answer(sent) as fetch:
        second = team.team_for("golda@example.com",
                               now=datetime(2026, 12, 17, 19, 0, tzinfo=timezone.utc))
    assert first["next_call"]["date"] == "2026-12-17"
    assert second["next_call"]["date"] == "2026-12-24"
    assert fetch.call_count == 0, "the board was asked again"


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_view_answers_the_signed_in_person_s_own_team(client, person):
    """The view answers for the person who is signed in, and nobody else."""
    client.force_login(person)
    verified(client)
    with mock.patch.object(team, "_fetch", return_value=A_TEAM) as fetch:
        response = client.get("/api/team/")
    assert response.status_code == 200
    assert response.json()["team"]["name"] == "Sudan"
    assert fetch.called


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_view_answers_nothing_when_the_email_is_not_verified(client, person):
    """An unverified address may belong to somebody else, and the team would
    then be the wrong one."""
    client.force_login(person)
    with mock.patch.object(team, "_fetch") as fetch:
        response = client.get("/api/team/")
    assert response.status_code == 200
    assert response.json()["team"] is None
    fetch.assert_not_called()


def test_the_view_is_for_signed_in_people_only(client):
    """Nobody else may ask: a team roster is not for the public."""
    assert client.get("/api/team/").status_code in (401, 403)


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example",
                   VOLKIT_TASK_BOARD_TOKEN="the-secret",
                   VOLKIT_TASK_BOARD_ROLE="Stakeholder")
def test_the_view_says_who_may_put_someone_on_the_team(client, person, db):
    """Whether this person may add a member is said here, and nowhere else:
    the server is the gate, and the button in the card is a convenience."""
    client.force_login(person)
    verified(client)
    with mock.patch.object(team, "_fetch", return_value=A_TEAM):
        assert client.get("/api/team/").json()["can_edit"] is False

    from django.contrib.auth import get_user_model
    editor = get_user_model().objects.create_user(username="c@example.org",
                                                  email="c@example.org",
                                                  is_staff=True)
    client.force_login(editor)
    verified(client)
    with mock.patch.object(team, "_fetch", return_value=A_TEAM):
        assert client.get("/api/team/").json()["can_edit"] is True


@pytest.mark.parametrize("unset", ["VOLKIT_TASK_BOARD_URL", "VOLKIT_TASK_BOARD_TOKEN",
                                   "VOLKIT_TASK_BOARD_ROLE"])
def test_an_editor_is_not_offered_the_add_when_the_write_is_closed(client, db, settings, unset):
    """Each of the board, the secret and the volunteer role unset closes the
    write, and the card does not offer the control."""
    from django.contrib.auth import get_user_model
    settings.VOLKIT_TASK_BOARD_URL = "https://tasks.example"
    settings.VOLKIT_TASK_BOARD_TOKEN = "the-secret"
    settings.VOLKIT_TASK_BOARD_ROLE = "Stakeholder"
    setattr(settings, unset, "")
    editor = get_user_model().objects.create_user(username="c@example.org",
                                                  email="c@example.org",
                                                  is_staff=True)
    client.force_login(editor)
    verified(client)
    with mock.patch.object(team, "_fetch", return_value=A_TEAM):
        assert client.get("/api/team/").json()["can_edit"] is False


# --- the section is on the page --------------------------------------------

@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_section_is_a_card_of_the_grid(client, started):
    """It brings its own heading and body, so it is a card of its own."""
    client.force_login(started)
    body = client.get("/").content.decode()
    assert '<section class="card team-section" data-card="team"' in body
    assert '<h3 class="team-heading" id="team-heading">Your team</h3>' in body


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_section_stays_on_the_page_when_there_is_no_team(client, started, settings):
    settings.VOLKIT_TASK_BOARD_URL = "https://board.example"
    client.force_login(started)
    body = client.get("/").content.decode()
    assert 'data-card="team"' in body and "<volkit-team" in body


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_an_editor_keeps_the_card_with_an_empty_team(client, editor):
    """The card is where the first member is put on the team, so an editor
    keeps it even when there is nobody on the team yet."""
    client.force_login(editor)
    body = client.get("/").content.decode()
    assert 'data-card="team"' in body
    assert "<volkit-team" in body


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_element_asks_this_app_for_the_team(client, started):
    client.force_login(started)
    body = client.get("/").content.decode()
    assert '<volkit-team data-up="http://testserver" data-skeleton="team"></volkit-team>' in body


def test_the_page_brings_the_component(client, started):
    client.force_login(started)
    body = client.get("/").content.decode()
    assert '<script src="/static/team.js" defer></script>' in body


def test_the_section_is_off_when_the_task_board_is_not_set(client, started, settings):
    """An unset setting means the card is off, not an error: it says so."""
    settings.VOLKIT_TASK_BOARD_URL = ""
    client.force_login(started)
    page = client.get("/").content.decode()
    assert 'data-card="team"' in page and "Not set up on this site yet." in page
    assert "<volkit-team" not in page


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_the_section_is_on_when_the_task_board_is_set(client, started):
    client.force_login(started)
    assert 'data-card="team"' in client.get("/").content.decode()


# --- where the section sits ------------------------------------------------

def cards():
    """The home dashboard's cards."""
    return json.loads(HOME.read_text())["cards"]


def test_the_section_is_beside_the_cases():
    """The team takes the narrow side of the cases' row."""
    card = next(c for c in cards() if c["id"] == "team")
    assert card["w"] == 5


def test_the_section_sits_beside_the_cases():
    """A person reads the dashboard's top row from the left."""
    order = [c["id"] for c in cards()]
    assert order.index("cases") < order.index("team")


def test_the_top_row_of_the_dashboard_is_still_full():
    """A row that ends early leaves a hole, and a hole looks like something
    that went wrong."""
    row, x = [], 0
    for c in cards():
        if c.get("sidebar"):
            continue
        w = int(c.get("w", 4))
        if x + w > 12:
            break
        row.append(c["id"])
        x += w
    assert x == 12, f"the top row is not full: {row}"


# --- the styles ------------------------------------------------------------

def rules(css):
    """The rules of a stylesheet, as (selector, declarations)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [(" ".join(selector.split()), " ".join(declarations.split()))
            for selector, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


def test_the_classes_the_component_uses_are_styled():
    """A class the script puts on the page has a rule in the stylesheet."""
    js = TEAM_JS.read_text()
    css = page_css()
    for name in ("team-list", "team-row", "team-badge", "team-name",
                 "team-role", "team-more", "team-call", "team-call-words",
                 "team-calendar",
                 "team-add", "team-editor", "team-editor-label",
                 "team-editor-field", "team-editor-error", "team-editor-row",
                 "team-message", "team-quiet"):
        assert name in js, "%s is not used by the script" % name
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


def test_the_classes_the_section_s_own_file_uses_are_styled():
    """The heading and the line under it: the section's own file puts them
    there."""
    template = TEAM_TEMPLATE.read_text()
    css = page_css()
    for name in ("team-section", "team-head", "team-heading", "team-sub"):
        assert name in template, "%s is not used by the section" % name
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


def test_the_badge_on_a_person_is_a_circle():
    """The letters on a badge sit in a round shape."""
    css = page_css()
    decls = [d for s, d in rules(css) if s == ".team-badge"]
    assert decls
    declarations = decls[0].replace(" ", "")
    assert "border-radius:50%" in declarations
    assert "width:var(--theme-shape-badge-team)" in declarations
    assert "height:var(--theme-shape-badge-team)" in declarations


def test_the_name_is_on_the_left_and_the_role_on_the_right():
    """The name takes the room, and the role sits at the other end."""
    css = page_css()
    name = [d for s, d in rules(css) if s == ".team-name"][0]
    role = [d for s, d in rules(css) if s == ".team-role"][0]
    assert "flex:1" in name.replace(" ", "")
    assert "text-align:end" in role.replace(" ", "")


def test_the_element_holds_its_parts_one_under_the_other():
    """A custom element is inline otherwise, and the list, the call line and
    the button would sit side by side."""
    css = page_css()
    decls = [d for s, d in rules(css) if s == "volkit-team"]
    assert decls, "the element the card holds has no rule"
    assert "display:grid" in decls[0].replace(" ", "")


def test_the_calendar_is_drawn_and_not_a_character():
    """The mark is drawn by the stylesheet, in the colour of the words beside
    it, and it is a small square of its own."""
    css = page_css()
    decls = [d for s, d in rules(css) if s == ".team-calendar"]
    assert decls, "the calendar has no rule"
    declarations = decls[0].replace(" ", "")
    assert "width:var(--theme-shape-calendar)" in declarations
    assert "height:var(--theme-shape-calendar)" in declarations
    # The rings a calendar hangs on, drawn in the colour of the line.
    drawn = [d for s, d in rules(css) if s.startswith(".team-calendar::")]
    assert drawn, "the calendar is a plain square"


def test_the_call_line_holds_the_calendar_and_the_words():
    """The line is a row: the mark and the words beside it."""
    css = page_css()
    decls = [d for s, d in rules(css) if s == ".team-call"][0]
    assert "display:flex" in decls.replace(" ", "")


def test_no_size_or_colour_of_the_section_is_written_outside_the_theme():
    """The section's rules name the theme's values, and write none of their own."""
    css = page_css()
    for selector, declarations in rules(css):
        if "team" not in selector:
            continue
        written = re.sub(r"var\([^)]*\)", "", declarations)
        assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", written), \
            "%s writes a colour" % selector
        assert not re.findall(r"\brgba?\(", written), \
            "%s writes an rgb colour" % selector
        assert not re.findall(r"\d*\.?\d+px", written), \
            "%s writes a size" % selector


def test_the_component_names_no_host_of_its_own():
    """The component talks to the backend it is given, in data-up. No hostname
    in the file: the same file works on every host."""
    text = re.sub(r"/\*.*?\*/", "", TEAM_JS.read_text(), flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    assert "http://" not in text and "https://" not in text


def test_the_component_writes_no_markup():
    """Dynamic data reaches the page as text, never as markup."""
    js = TEAM_JS.read_text()
    assert "innerHTML" not in js
    assert "insertAdjacentHTML" not in js


# --- the component's own tests ---------------------------------------------

def test_the_component_does_what_a_person_needs(component_tests):
    """The component's own rules are checked by the Node test: the rows it
    shows, the "You" beside the reader, the button that opens the rest of the
    list, and the card hiding when there is nothing to show."""
    assert component_tests is None


def test_a_board_that_cannot_be_read_is_a_503_not_an_empty_team(client, started, settings, monkeypatch):
    cache.clear()
    settings.VOLKIT_TASK_BOARD_URL = "https://board.example"
    monkeypatch.setattr("dashboard.team.email_verified", lambda request: True)
    client.force_login(started)
    with mock.patch("dashboard.team._fetch", side_effect=OSError("down")) as asked:
        assert client.get("/api/team/").status_code == 503
        assert client.get("/api/team/").status_code == 503
    assert asked.call_count == 1


def test_the_bar_names_no_team_on_an_unverified_email(client, person, settings):
    settings.VOLKIT_TASK_BOARD_URL = "https://board.example"
    client.force_login(person)
    with mock.patch("dashboard.nav.team_for", return_value={"name": "Sudan", "members": []}) as asked:
        assert "team" not in client.get("/api/nav/").json()["me"]
    assert not asked.called


def test_the_answer_says_why_something_is_missing(client, person, settings):
    settings.VOLKIT_TASK_BOARD_URL = ""
    person.is_staff = True
    person.save()
    client.force_login(person)
    data = client.get("/api/team/").json()
    assert data["unverified"] is True and data["add_closed"] is True


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_a_board_that_did_not_answer_one_person_is_not_asked_for_the_next():
    """The wait is the board's, so one person's wait stands for everybody's."""
    with answer(A_TEAM):
        assert team.team_for("held@example.com")
    with mock.patch.object(team, "_fetch", side_effect=TimeoutError("slow")) as asked:
        assert team.team_for("first@example.com") is None
        assert team.team_for("second@example.com") is None
        assert asked.call_count == 1
        # A roster already held is shown; an empty one is a failure, not "no team".
        assert team.team_for("held@example.com")
        assert team.team_failed("second@example.com") and not team.team_failed("held@example.com")


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_an_answer_that_fails_for_one_person_is_not_everybody_s():
    refused = HTTPError("https://tasks.example/", 500, "error", {}, None)
    for error in (refused, ValueError("not a team")):
        cache.clear()
        with mock.patch.object(team, "_fetch", side_effect=error) as asked:
            team.team_for("first@example.com")
            assert not team.team_failed("second@example.com")
            team.team_for("second@example.com")
        assert asked.call_count == 2


@override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example")
def test_a_write_the_board_took_ends_the_wait():
    with mock.patch.object(team, "_fetch", side_effect=TimeoutError("slow")):
        team.team_for("first@example.com")
    team.forget("second@example.com")
    with answer(A_TEAM):
        assert team.team_for("second@example.com")
