"""The files the dashboard app ships with: the card list of the home dashboard, and
the example of one in the technical reference (docs/reference.md).

They are read as files, so a card that cannot work is found here rather than by a
person on a page.
"""

import json
import re
from pathlib import Path

import pytest
from django.conf import settings

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "dashboards" / "home.json"
README = ROOT / "docs" / "reference.md"
TEMPLATES = ROOT / "dashboard" / "templates"
STATIC = ROOT / "dashboard" / "static"
TAG = re.compile(r"^[a-z][a-z0-9]*-[a-z0-9-]+$")


@pytest.fixture
def cards():
    return json.loads(HOME.read_text())["cards"]


def test_every_card_has_its_own_id(cards):
    ids = [c.get("id") for c in cards]
    assert all(ids), "a card has no id"
    assert len(ids) == len(set(ids)), "two cards share an id"


def test_every_card_is_shaped_like_a_card(cards):
    for c in cards:
        kinds = [k for k in ("template", "section", "app", "script") if k in c]
        if kinds == ["app", "script"]:
            # The one allowed pair: an app's component, by a relative path on the app.
            script = c["script"]
            assert not re.match(r"^([a-z][a-z0-9+.-]*:|/)", script) and ".." not in script.split("/"), (
                f"{c['id']}: with an app, script is a relative path"
            )
        else:
            assert len(kinds) == 1, f"{c['id']}: needs exactly one of template, section, app, script"
        if c.get("sidebar") or c.get("in_section"):
            # A card in the sidebar: the page's own column gives it its width.
            # A card inside a section: the section gives it its place.
            assert "w" not in c, f"{c['id']}: a card off the grid has no width out of twelve"
            continue
        assert 1 <= int(c.get("w", 4)) <= 12, f"{c['id']}: w is out of 12"


def test_a_card_says_where_it_sits(cards):
    """A card on the grid says where it sits: the column and the row, or
    nothing. A card that says half of it is a mistake in the file."""
    for c in cards:
        if c.get("sidebar") or c.get("in_section"):
            assert "x" not in c and "y" not in c, f"{c['id']}: a card off the grid is not placed"
            continue
        assert "x" in c and "y" in c or "x" not in c and "y" not in c, (
            f"{c['id']}: a card on the grid says where it sits, or says nothing"
        )


def test_every_card_names_files_that_exist(cards):
    for c in cards:
        if "template" in c:
            path = TEMPLATES / c["template"]
        elif "section" in c:
            path = TEMPLATES / c["section"]
        elif "app" in c:
            continue  # an app's component; the App row, or a path on the app, names the file
        elif "script" in c:
            script = c["script"]
            if "://" in script:
                continue  # another origin's file; the view checks it is an app's origin
            path = STATIC / script
        else:
            continue  # an app's component; the App row names the file
        assert path.is_file(), f"{c['id']}: {path.name} does not exist"


def test_every_card_is_a_custom_element_name(cards):
    for c in cards:
        if "template" in c or "section" in c:
            continue
        assert TAG.match(c.get("tag", "")), f"{c['id']}: {c.get('tag')!r} is not a custom element name"


def test_every_required_setting_is_a_setting(cards):
    for c in cards:
        if "requires" in c:
            assert hasattr(settings, c["requires"]), f"{c['id']}: there is no setting {c['requires']}"


def test_the_readme_example_names_settings_that_exist():
    names = re.findall(r'"requires":\s*"([A-Z_]+)"', README.read_text())
    assert names, "the README shows no requires"
    for name in names:
        assert hasattr(settings, name), f"the README names {name}, which is not a setting"


def test_a_cards_title_level_is_one_we_know(cards):
    for c in cards:
        assert c.get("title_level", "") in ("", "eyebrow"), (
            f"{c['id']}: title_level {c.get('title_level')!r} is not a level"
        )


def test_the_top_row_of_the_dashboard_is_full(cards):
    """The top row of the grid reads as the columns of the mock: Do this next on
    the left, a narrow card on the right. A row that ends early leaves a hole,
    and a hole looks like something that went wrong. The sidebar is not a card
    of the grid: it has the page's own column, beside the grid.
    """
    row, x = [], 0
    for c in cards:
        if c.get("sidebar") or c.get("in_section"):
            continue
        w = int(c.get("w", 4))
        if x + w > 12:
            break
        row.append(c["id"])
        x += w
    assert x == 12, f"the top row is not full: {row}"


def test_no_row_of_the_dashboard_ends_early(cards):
    """Every row of the grid is full, not only the first one. The grid packs the
    cards left to right in the file's order, twelve columns a row, so a row
    that ends early leaves a hole."""
    row, x = [], 0
    for c in cards:
        if c.get("sidebar") or c.get("in_section"):
            continue
        w = int(c.get("w", 4))
        if x + w > 12:
            assert x == 12, f"the row {row} ends early, at {x} columns"
            row, x = [], 0
        row.append(c["id"])
        x += w
    assert x == 12, f"the last row {row} ends early, at {x} columns"


def test_the_rows_of_the_dashboard_are_the_ones_the_mock_has(cards):
    """The dashboard reads as the mock: a wide card on the left, its partner
    beside it on the right, a row at a time. The order is the one a volunteer
    reads down."""
    grid = [c for c in cards if not c.get("sidebar") and not c.get("in_section")]
    rows, row, x = [], [], 0
    for c in grid:
        w = int(c["w"])
        if x + w > 12:
            rows.append(row)
            row, x = [], 0
        row.append(c["id"])
        x += w
    rows.append(row)
    assert rows[:6] == [
        ["do-this-next", "certificates"],
        ["cases", "team"],
        ["my-cases"],
        ["amplify-posts", "ask"],
        ["events"],
        ["activity-news", "activity-mine"],
    ], f"the rows are not the ones the mock has: {rows[:6]}"


def test_a_band_is_a_row_of_its_own(cards):
    """A card that spans the whole width is a band under the columns: it ends
    the row it is in, and the next card starts a row of its own."""
    grid = [c for c in cards if not c.get("sidebar") and not c.get("in_section")]
    rows, row, x = [], [], 0
    for c in grid:
        w = int(c["w"])
        if x + w > 12:
            rows.append(row)
            row, x = [], 0
        row.append(c["id"])
        x += w
    rows.append(row)
    for row in rows:
        if len(row) == 1:
            assert int(next(c["w"] for c in grid if c["id"] == row[0])) >= 12, (
                f"{row[0]}: a row of its own that is not a band"
            )


def test_a_band_names_its_cards(cards):
    """A band is named once, by the card that heads it: the name, and the line
    under it."""
    head = {}
    for c in cards:
        band = c.get("band")
        if not band:
            continue
        head.setdefault(band, c)
    for band, c in head.items():
        assert c.get("band_title"), f"{c['id']}: a band with no name"
        assert c.get("band_sub"), f"{c['id']}: a band with no line under its name"


def test_every_shape_a_card_names_is_one_the_kit_knows():
    """The dashboard file names the shape a card holds while it waits, and the
    kit holds the shapes.

    A name the kit does not know is a mistake in the file: the card holds the
    shape of its own rows instead, and the page is not broken — but the shape
    the file meant is not the one shown."""
    kit = (STATIC / "embed" / "kit.js").read_text()
    names = set(re.findall(r"^    ([a-z][a-z0-9-]*): \[", kit, re.M))
    assert names, "the kit holds no shapes"
    for path in sorted((ROOT / "dashboards").glob("*.json")):
        spec = json.loads(path.read_text())
        for c in spec.get("cards", []):
            if not c.get("skeleton"):
                continue
            assert c["skeleton"] in names, (
                f"{path.name}: {c['id']} names the shape {c['skeleton']!r}, "
                "and the kit does not hold it"
            )


def test_a_shape_a_card_names_is_a_name():
    """A shape is a name, not a word: it goes on the element as an attribute."""
    for path in sorted((ROOT / "dashboards").glob("*.json")):
        spec = json.loads(path.read_text())
        for c in spec.get("cards", []):
            if not c.get("skeleton"):
                continue
            assert re.fullmatch(r"[a-z][a-z0-9-]*", c["skeleton"]), (
                f"{path.name}: {c['id']} names the shape {c['skeleton']!r}, "
                "which is not a name"
            )
