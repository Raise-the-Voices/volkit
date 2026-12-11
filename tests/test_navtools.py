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


def test_the_person_to_ask_is_a_place_of_their_own():
    """The person a volunteer asks is where they go when they are stuck, so
    they are a place in the bar. They are spoken in the team chat, so that is
    where the link goes, and their mark is a person and not a chat."""
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="https://chat.example/sudan",
                           VOLKIT_HELP_NAME="amebo"):
        got = tools()
    assert [t["label"] for t in got] == ["Onboarding guide", "Team chat", "amebo"]
    assert got[2]["url"] == "https://chat.example/sudan"
    assert got[2]["kind"] == "person"


def test_a_person_with_no_name_is_left_out():
    """No name means nobody to ask, so nobody is in the bar."""
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="https://chat.example/sudan",
                           VOLKIT_HELP_NAME="   "):
        got = tools()
    assert [t["label"] for t in got] == ["Onboarding guide", "Team chat"]


def test_each_place_carries_the_kind_of_its_mark():
    """The kind is what the bar draws the mark from, so it says what the place
    is and not what it is called."""
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/",
                           VOLKIT_CASES_URL="https://cases.example/",
                           VOLKIT_TEAM_CHAT_URL="https://chat.example/sudan",
                           VOLKIT_HELP_NAME="amebo"):
        got = tools()
    assert [t["kind"] for t in got] == ["board", "cases", "guide", "chat", "person"]


def test_the_guide_is_the_one_the_onboarding_list_names():
    _, guide = onboarding_list()
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = tools()
    assert [t["label"] for t in got] == ["Onboarding guide"]
    assert got[0]["url"] == guide


def test_a_place_keeps_the_name_this_app_gives_it(db):
    """Every page of the product names a place the same way, when no admin has
    named it otherwise."""
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/",
                           VOLKIT_CASES_URL="", VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row()
    assert [t["label"] for t in got] == ["Task board", "Onboarding guide"]
    assert got[0]["url"] == "https://tasks.example/"


def test_an_admin_s_words_are_the_name_the_place_goes_by(db):
    """A place is named by whoever named it last: the settings say "Task board"
    and an admin says "Tasks", and both are the task board. The admin's words
    are the ones the bar shows, and the place keeps the kind of the place whose
    address it names."""
    from dashboard.models import NavPlace
    NavPlace.objects.create(label="Tasks", url="https://tasks.example/")
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/",
                           VOLKIT_CASES_URL="", VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row()
    assert [t["label"] for t in got] == ["Tasks", "Onboarding guide"]
    assert got[0]["kind"] == "board"
    assert got[0]["url"] == "https://tasks.example/"


def test_a_place_the_row_does_not_show_is_not_added(db):
    """The bar carries the places a volunteer goes to and nothing else. A place
    the settings do not name is the admin's own, and it is in the footer's list
    rather than in the bar."""
    from dashboard.models import NavPlace
    NavPlace.objects.create(label="RTV site", url="https://raisethevoices.org/")
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row()
    assert [t["label"] for t in got] == ["Onboarding guide"]


def test_the_same_place_is_one_link_whether_or_not_it_carries_a_slash(db):
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example",
                           VOLKIT_CASES_URL="", VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row()
    assert [t["label"] for t in got] == ["Task board", "Onboarding guide"]
    assert [t["url"] for t in got].count("https://tasks.example/") == 1


def test_no_address_is_in_the_row_twice(db):
    """The row holds no address twice for the same kind of place.

    The person and the chat are two different places, so an address they share
    is a link twice — one for the channel and one for the person in it."""
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/",
                           VOLKIT_CASES_URL="https://cases.example/",
                           VOLKIT_TEAM_CHAT_URL="https://chat.example/sudan",
                           VOLKIT_HELP_NAME="amebo"):
        got = row()
    labels = [t["label"] for t in got]
    assert labels == ["Task board", "Cases", "Onboarding guide", "Team chat", "amebo"]
    by_kind = {}
    for t in got:
        by_kind.setdefault(t["kind"], []).append(t["url"].rstrip("/"))
    for kind, addresses in by_kind.items():
        assert len(addresses) == len(set(addresses)), kind + " is a link twice"


def test_a_place_with_no_name_is_left_out(db):
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row()
    assert [t["label"] for t in got] == ["Onboarding guide"]


def test_the_account_menu_names_the_person_who_is_signed_in():
    """The menu opens on what is known of the person. A volunteer is named and
    told since when; the staff are named, with no badge of a volunteer."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "note.textContent = me.since" in js, "the name is not in the menu"
    assert "me.name + ' — volunteer since '" in js
    # The name is written before the branch that draws the badge, so a staff
    # member is named too.
    assert js.index("note.textContent") < js.index("if (me.since) {")


def test_the_bar_is_one_row():
    """The bar is one row: the name of the site, the places a volunteer goes to,
    and the person who is signed in. The places are in the bar itself."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "'bn-bar'" in js
    assert "'bn-places'" in js
    assert "bar.appendChild(this.wordmark" in js, "the name is not in the bar"
    assert "bar.appendChild(this.places)" in js, "the places are not in the bar"
    assert "inner.appendChild(this.places)" not in js, "the places have a row of their own"
    # The row's own room puts the name at one end and the person at the other.
    assert "justify-content: space-between" in js, "the row does not spread"


def test_the_bar_carries_the_name_of_the_site_and_nothing_more():
    """What this place is, the page's own heading says. The bar has one job,
    which is to take a person where they go."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "Your volunteer home" not in js, "the bar says what this place is"
    assert "bn-slash" not in js
    assert "bn-tagline" not in js


def test_the_places_are_words_that_say_what_they_are():
    """A place says its name and where it goes, and nothing else. There is no
    shape in front of the name and no box round it: the bar is one row of
    words, and the eye goes to the words."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "'bn-tool'" in js
    assert "bn-mark" not in js, "a place carries a mark of its own"
    assert "KINDS" not in js, "the bar draws a shape for a kind of place"
    # The place sits on the bar's own ground: no white box of its own.
    pill = [ln for ln in js.splitlines() if "site-nav .bn-tool {" in ln][0]
    assert "background:" not in pill, "the place has a background of its own"
    assert "border:" not in pill, "the place has a border of its own"
    assert "markOf" not in js, "a place is given a shape by its name"


def test_the_places_go_behind_a_button_on_a_narrow_screen():
    """The bar is one row on every screen. On a narrow one the places would not
    fit in it, so a button opens them under the bar."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "'bn-burger'" in js
    assert "aria-controls" in js, "the button does not say which places it opens"
    assert "bn-open" in js, "the places do not open"
    assert "max-width: 1100px" in js, "the places do not go behind the button until they have to"


def test_one_address_is_one_link_though_the_tools_name_it_twice():
    """Two tools may name the same address: the team chat and the guide are
    often the same place. The row holds the address once."""
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="https://help.example/onboarding/",
                           VOLKIT_HELP_NAME=""):
        got = tools()
        assert [t["url"] for t in got].count("https://help.example/onboarding/") == 1


def test_the_row_reads_in_the_order_the_places_are_read(db):
    """The row reads in the order the places are read: the board, the cases,
    the guide, the chat, and the person to ask."""
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/",
                           VOLKIT_CASES_URL="https://cases.example/",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row()
    assert [t["label"] for t in got] == ["Task board", "Cases", "Onboarding guide"]
    assert [t["url"] for t in got] == ["https://tasks.example/", "https://cases.example/",
                                       "https://help.raisethevoices.org/onboarding/"]


def test_a_place_carries_no_arrow():
    """A place is words and nothing else: no shape, no arrow beside the name.
    The row of names is what a volunteer reads."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "bn-tool-out" not in js, "a place carries an arrow"
    assert "at.outside" not in js, "the bar tells which links leave the app"


def test_the_page_you_are_on_has_a_ground_of_its_own():
    """The current page is not told apart by a colour alone."""
    js = (STATIC / "embed" / "nav.js").read_text()
    line = [ln for ln in js.splitlines() if 'bn-tool[aria-current="page"]' in ln][0]
    assert "background" in line, "the current page has no ground of its own"


def test_the_listeners_of_the_bar_go_with_the_bar():
    """The bar puts listeners on the document. A bar that is taken off the page
    takes them with it, or they close the places of a bar that is not there.

    One abort controller holds them all, so one call takes them off."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "disconnectedCallback()" in js, "the bar does not clean up after itself"
    assert "this.abort.abort()" in js, "a listener is left behind"
    assert js.count("{ signal: signal }") + js.count("{ signal: this.abort.signal }") >= 2, \
        "not every listener is on the controller"


def test_the_places_are_a_group_with_a_name():
    """The button says which places it opens, and the places say what they are."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "row.setAttribute('role', 'group')" in js
    assert "aria-label" in js


def test_in_the_panel_the_places_are_a_list_of_their_own():
    """On a narrow screen each place is a row of its own, the width of the
    panel, so a thumb can follow them down."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "site-nav .bn-places .bn-tool { width: 100%;" in js


def test_the_places_take_the_focus_and_the_button_takes_it_back():
    """The keyboard follows the places: the first place is the one that is read,
    and Escape puts the focus back on the button that opened them."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "var first = places.querySelector('a');" in js, "the first place is not found"
    assert "if (first) first.focus();" in js, "the first place is not the one that is read"
    assert "if (returnFocus) button.focus();" in js, "Escape does not go back to the button"
    assert "close(true);" in js, "Escape does not give the focus back"
    assert "close(false);" in js, "a click elsewhere takes the focus with it"


def test_the_button_that_opens_the_places_sits_beside_the_person():
    """The two controls a volunteer reaches for are together at the right of
    the row: the button that opens the places, and the person's own initials.
    The button is put in the bar before the account, and where the button is
    shown the account follows it with a small gap, so the two are side by side."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "if (burger) bar.appendChild(burger);" in js
    assert js.index("if (burger) bar.appendChild(burger);") < js.index("bar.appendChild(this.account("), \
        "the button is not in front of the person"
    assert "site-nav .bn-bar > .bn-burger { margin-left: var(--theme-space-8, 8px); }" in js, \
        "the person is not beside the button"
    assert "site-nav .bn-bar > .bn-account { margin-left: auto; }" not in js, \
        "the room is asked for twice"


def test_the_person_who_is_signed_in_is_at_the_right_of_the_row():
    """The row reads left to right: the name of the site, the places, and the
    person who is signed in at the right of it.

    The room that puts them there is the row's own: the row spreads what it
    holds, so the name is at one end and the person at the other. The account
    asks for no room of its own, because asking twice would take the person's
    place away from it.

    The gap that puts the two controls side by side belongs to the narrow
    screen, where the button is there to sit beside; on a wide screen the
    button is not there, and the account is at the far right on its own."""
    js = (STATIC / "embed" / "nav.js").read_text()
    account = [ln for ln in js.splitlines() if "site-nav .bn-account {" in ln][0]
    assert "margin-left: auto" not in account, "the room is asked for twice"
    bar = [ln for ln in js.splitlines() if "site-nav .bn-bar {" in ln][0]
    assert "justify-content: space-between" in bar, "the row does not spread"
    gap = "site-nav .bn-bar > .bn-burger { margin-left: var(--theme-space-8, 8px); }"
    assert js.count(gap) == 1, \
        "the gap between the button and the person is asked for twice"


def test_the_places_do_not_wrap_onto_a_second_line():
    """The places are one row at every width: they do not wrap, and they go
    behind the button at the width where they would not fit. The width is the
    one where the page itself drops its sidebar, so the two change together."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "site-nav .bn-places { display: flex; flex-wrap: nowrap;" in js, \
        "the places wrap onto a second line"


def test_a_place_carries_a_note_when_there_is_one():
    """A place says its name, and beside it what the place is for: how much of
    it is waiting, or who to ask. A place with no note carries none."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "bn-tool-note" in js, "the bar draws no note"
    assert "t.note" in js, "the bar reads no note"


def test_the_styles_are_in_named_sections():
    """The styles are one array of rules. The sections say what each group of
    rules is for, so the file can be read without counting rules."""
    js = (STATIC / "embed" / "nav.js").read_text()
    for heading in ("the bar:", "the places:", "the account:",
                    "the button that opens the places", "the narrow screen:"):
        assert f"// --- {heading}" in js, f"the section {heading} is not marked"
