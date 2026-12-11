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
                                         "Team chat"]
    assert got[0]["url"] == "https://tasks.example/board"
    assert got[1]["url"] == "https://cases.example/"
    assert got[3]["url"] == "https://chat.example/sudan"


def test_the_person_to_ask_is_not_a_place_of_its_own():
    """A name is a person, not a place a volunteer goes to. The name is on the
    task card, which is where it is asked of."""
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="https://chat.example/sudan",
                           VOLKIT_HELP_NAME="amebo"):
        got = tools()
    assert [t["label"] for t in got] == ["Onboarding guide", "Team chat"]


def test_the_guide_is_the_one_the_onboarding_list_names():
    _, guide = onboarding_list()
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = tools()
    assert [t["label"] for t in got] == ["Onboarding guide"]
    assert got[0]["url"] == guide


def test_a_place_the_row_already_shows_takes_its_name():
    """One address is one link. The admin's own words are the ones shown, and
    the row keeps the order it had."""
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/",
                           VOLKIT_CASES_URL="", VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row([{"label": "Tasks", "url": "https://tasks.example/"}])
    assert [t["label"] for t in got] == ["Tasks", "Onboarding guide"]
    assert got[0]["url"] == "https://tasks.example/"


def test_a_place_the_row_does_not_show_is_added():
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row([{"label": "RTV site", "url": "https://raisethevoices.org/"}])
    assert got[-1] == {"label": "RTV site", "url": "https://raisethevoices.org/"}


def test_the_same_place_is_one_link_whether_or_not_it_carries_a_slash():
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example",
                           VOLKIT_CASES_URL="", VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row([{"label": "Tasks", "url": "https://tasks.example/"}])
    assert [t["label"] for t in got] == ["Tasks", "Onboarding guide"]
    assert [t["url"] for t in got].count("https://tasks.example/") == 1


def test_no_address_is_in_the_row_twice():
    """The same address, named by a setting and by an admin, is one link. The
    row holds no address twice, whatever it is called."""
    _, guide = onboarding_list()
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/",
                           VOLKIT_CASES_URL="https://cases.example/",
                           VOLKIT_TEAM_CHAT_URL="https://chat.example/sudan",
                           VOLKIT_HELP_NAME="amebo"):
        got = row([{"label": "Cases", "url": "https://cases.example/"},
                   {"label": "Handbook", "url": guide},
                   {"label": "Tasks", "url": "https://tasks.example/"}])
    addresses = [t["url"].rstrip("/") for t in got]
    assert len(addresses) == len(set(addresses))
    assert [t["label"] for t in got] == ["Tasks", "Cases", "Handbook", "Team chat"]


def test_a_place_with_no_name_is_left_out():
    with override_settings(VOLKIT_TASK_BOARD_URL="", VOLKIT_CASES_URL="",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row([{"label": "", "url": "https://raisethevoices.org/"}])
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
    """The bar is one row: the name of the site, the places a volunteer goes
    to, and the person who is signed in."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "'bn-bar'" in js
    assert "'bn-tools'" in js
    assert "bar.appendChild(this.wordmark" in js, "the name is not in the bar"
    assert "bar.appendChild(tools)" in js, "the places are not in the bar"
    assert "'bn-top'" not in js, "the bar is still two rows"


def test_the_bar_carries_the_name_of_the_site_and_nothing_more():
    """What this place is, the page's own heading says. The bar has one job,
    which is to take a person where they go."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "Your volunteer home" not in js, "the bar says what this place is"
    assert "bn-slash" not in js
    assert "bn-tagline" not in js


def test_the_places_are_pills_that_say_what_they_are():
    """A place is a pill that says its name and where it goes. Nothing else is
    drawn in front of it: a shape that says nothing but "this is a place" is
    clutter."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "'bn-tool'" in js
    assert "'bn-mark" not in js, "a shape is drawn in front of the place"
    assert "markOf" not in js, "a place is given a shape of its own"
    assert "aria-hidden" in js, "something in the bar is read out as a word"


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


def test_the_name_an_admin_gave_wins_over_the_name_the_setting_gave():
    """The admin's own words are the ones shown."""
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/",
                           VOLKIT_CASES_URL="https://cases.example/",
                           VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row([{"label": "Cases", "url": "https://cases.example/"}])
    assert [t["label"] for t in got] == ["Task board", "Cases", "Onboarding guide"]
    assert [t["url"] for t in got] == ["https://tasks.example/", "https://cases.example/",
                                       "https://help.raisethevoices.org/onboarding/"]


def test_the_row_keeps_the_place_an_address_had():
    """An address an admin names again keeps the place it had in the row: the
    row still reads in the order it did."""
    with override_settings(VOLKIT_TASK_BOARD_URL="https://tasks.example/",
                           VOLKIT_CASES_URL="", VOLKIT_TEAM_CHAT_URL="", VOLKIT_HELP_NAME=""):
        got = row([{"label": "Tasks", "url": "https://tasks.example/"}])
    assert [t["label"] for t in got] == ["Tasks", "Onboarding guide"]


def test_a_place_on_another_site_says_so():
    """The link leaves this app, and the pill shows it."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "function where(href)" in js
    assert "bn-tool-out" in js
    assert "at.outside" in js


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
    assert "site-nav .bn-tools .bn-tool { width: 100%;" in js


def test_the_places_take_the_focus_and_the_button_takes_it_back():
    """The keyboard follows the places: the first place is the one that is read,
    and Escape puts the focus back on the button that opened them."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "var first = tools.querySelector('a');" in js, "the first place is not found"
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
    assert "site-nav .bn-bar > .bn-burger + .bn-account { margin-left: var(--theme-space-8, 8px); }" in js, \
        "the person is not beside the button"
    assert "site-nav .bn-bar > .bn-account { margin-left: auto; }" not in js, \
        "the room is asked for twice"


def test_the_person_who_is_signed_in_is_at_the_right_of_the_row():
    """The row reads left to right: the name of the site, the places, and the
    person who is signed in at the right of it.

    The room that pushes them there is asked for once, on the account. The gap
    that puts the two controls side by side belongs to the narrow screen, where
    the button is there to sit beside; on a wide screen the button is not
    there, and the account is at the far right on its own.

    The gap is asked for in one place only. The rule that gives it outranks the
    account's own room, so a second copy of it on the wide screen would take
    the account's place away from it."""
    js = (STATIC / "embed" / "nav.js").read_text()
    account = [ln for ln in js.splitlines() if "site-nav .bn-account {" in ln][0]
    assert "margin-left: auto" in account, "the person is not pushed to the right"
    gap = "site-nav .bn-bar > .bn-burger + .bn-account"
    narrow = [ln for ln in js.splitlines() if "@media (max-width: 1100px)" in ln][0]
    assert gap in narrow, \
        "the gap between the button and the person is not asked for on the narrow screen"
    assert js.count(gap) == 1, \
        "the gap between the button and the person is asked for on the wide screen too"


def test_the_places_do_not_wrap_onto_a_second_line():
    """The bar is one row at every width: the places do not wrap, and they go
    behind the button at the width where they would not fit. The width is the
    one where the page itself drops its sidebar, so the two change together."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "site-nav .bn-tools { display: flex; flex-wrap: nowrap;" in js, \
        "the places wrap onto a second line"


def test_a_place_carries_no_note():
    """A place says its name and where it goes, and nothing else. The nav
    server sends no note, so the bar draws none."""
    js = (STATIC / "embed" / "nav.js").read_text()
    assert "bn-tool-note" not in js, "the bar draws a note that is never sent"
    assert "t.note" not in js, "the bar reads a note that is never sent"


def test_the_styles_are_in_named_sections():
    """The styles are one array of rules. The sections say what each group of
    rules is for, so the file can be read without counting rules."""
    js = (STATIC / "embed" / "nav.js").read_text()
    for heading in ("the bar:", "the places:", "the account:",
                    "the button that opens the places", "the narrow screen:"):
        assert f"// --- {heading}" in js, f"the section {heading} is not marked"
