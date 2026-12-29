"""The sidebar: the page's own column beside the grid, where Getting started
sits and stays in view while the page scrolls.

The mock (demos.linkedtrust.us/i/rtv-started-dash/) puts the onboarding list
in a sticky column on the left. A card of the grid cannot do that: the grid
holds the card in a cell, and a card cannot travel out of its cell. So the card
leaves the grid, and the page gives it a column of its own.
"""

import re
from pathlib import Path
from sources import page_css

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
CSS = page_css()


def rule(selector):
    """What one selector says."""
    found = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
    assert found, "no rule for %s" % selector
    return found.group(1)


def media(query):
    """The rules inside a media query."""
    start = CSS.index("@media (" + query)
    i = CSS.index("{", start)
    depth, j = 1, i + 1
    while depth:
        if CSS[j] == "{":
            depth += 1
        elif CSS[j] == "}":
            depth -= 1
        j += 1
    return CSS[i + 1:j - 1]


def test_the_getting_started_card_is_in_the_sidebar(client, started):
    """The card is in the page's own column, beside the grid."""
    client.force_login(started)
    page = client.get("/").content.decode()
    side = page.index('<aside class="dash-side">')
    end = page.index("</aside>")
    grid = page.index("<dashboard-grid")
    assert side < end <= grid, "the sidebar is not beside the grid"
    assert 'data-card="getting-started"' in page[side:end]


def test_the_grid_holds_the_cards_a_person_arranges(client, started):
    """The grid holds the rest, and only the rest."""
    client.force_login(started)
    page = client.get("/").content.decode()
    grid = page.index("<dashboard-grid")
    end = page.index("</dashboard-grid>")
    assert 'data-card="getting-started"' not in page[grid:end]


def test_the_sidebar_stays_in_view_while_the_page_scrolls():
    """The column is sticky: the card stays on the page as the grid scrolls."""
    assert "position: sticky" in rule(".dash-side")


def test_the_sidebar_may_travel_down_the_page():
    """A sticky box is held by its own box: the column must not be stretched
    to the height of the grid, or the card has nowhere to go."""
    assert "align-items: start" in rule(".dash-cols")


def test_the_sidebar_holds_one_column_and_the_grid_the_rest():
    rule_text = rule(".dash-cols")
    assert "grid-template-columns" in rule_text
    assert "minmax(0, 1fr)" in rule_text, "the grid does not take the rest of the page"


def test_the_sidebar_sits_above_the_grid_when_the_page_is_narrow():
    """Below the width where the grid needs the whole page, the sidebar is a
    row of its own above it, and it does not stick."""
    block = media("max-width: 1100px)")
    assert re.search(r"\.dash-side\s*\{[^}]*position:\s*static", block)


def test_the_sidebar_card_takes_the_page_s_width_when_it_is_a_row():
    """A row of its own above the grid is the page's width, not the sidebar's."""
    block = media("max-width: 1100px)")
    assert re.search(r"\.dash-side \.card\s*\{[^}]*width:\s*auto", block)


def test_a_sidebar_card_with_nothing_to_show_hides():
    """The grid takes a card off the grid when it has nothing to show. The
    sidebar has no grid to do it, so the card hides itself."""
    found = re.search(r"\.dash-side \.card:not\(:has\((.*?)\)\)\s*\{([^}]*)\}", CSS, re.S)
    assert found, "the sidebar has no rule for a card with nothing in it"
    condition, declarations = found.groups()
    assert "display: none" in declarations
    for part in (".card-header", "[hidden]", ":empty"):
        assert part in condition, "the rule does not look at %s" % part


def test_the_sidebar_s_width_comes_from_the_theme():
    assert "var(--theme-width-side)" in rule(".dash-side .card")


def test_a_stacked_sidebar_is_as_wide_as_the_cards_under_it():
    """Beside the grid the sidebar keeps a space for it. Stacked above it there is
    nothing beside it, and the space would leave its card narrower than the rest."""
    narrow = CSS[CSS.index("@media (max-width: 1100px)"):]
    stacked = next(line for line in narrow.splitlines() if line.strip().startswith(".dash-side {"))
    assert "margin-inline-end: 0" in stacked
