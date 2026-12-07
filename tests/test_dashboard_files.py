"""The files the dashboard app ships with: the card list of the home dashboard, and
the example of one in the README.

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
README = ROOT / "README.md"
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
        assert len(kinds) == 1, f"{c['id']}: needs exactly one of template, section, app, script"
        if c.get("sidebar") or c.get("in_section"):
            # A card in the sidebar: the page's own column gives it its width.
            # A card inside a section: the section gives it its place.
            assert "w" not in c, f"{c['id']}: a card off the grid has no width of its own"
        else:
            assert 1 <= int(c.get("w", 4)) <= 12, f"{c['id']}: w is out of 12"


def test_a_card_says_where_it_sits(cards):
    """A card on the grid says the column and the row. The two go together: one
    of them alone is a mistake in the file."""
    for c in cards:
        if c.get("sidebar"):
            assert "x" not in c and "y" not in c, f"{c['id']}: a card in the sidebar is not on the grid"
            continue
        if c.get("in_section"):
            # A card inside a section: the section's own place is its place.
            assert "x" not in c and "y" not in c, f"{c['id']}: a card in a section is not on the grid"
            continue
        assert "x" in c and "y" in c, f"{c['id']}: a card on the grid says where it sits"
        assert 0 <= int(c["x"]) < 12, f"{c['id']}: x is out of 12"
        assert int(c["y"]) >= 0, f"{c['id']}: y is not a row"


def test_every_card_names_files_that_exist(cards):
    for c in cards:
        if "template" in c:
            path = TEMPLATES / c["template"]
        elif "section" in c:
            path = TEMPLATES / c["section"]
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


def test_the_rows_of_the_dashboard_are_full(cards):
    """Two cards never share a column of the same row, and no card reaches past
    the last column."""
    placed = []
    for c in cards:
        if c.get("sidebar") or c.get("in_section"):
            continue
        x, w, y = int(c["x"]), int(c["w"]), int(c["y"])
        assert x + w <= 12, f"{c['id']}: the card reaches past the last column"
        for other, ox, ow, oy in placed:
            if oy != y:
                continue
            assert x + w <= ox or ox + ow <= x, f"{c['id']} and {other} are in the same place"
        placed.append((c["id"], x, w, y))


def test_the_file_s_order_is_the_reading_order(cards):
    """The file is the order a person reads the cards in: the middle column
    from the top, then the narrow column beside it. A card that spans the whole
    width is a band under the columns, so it reads after them."""
    grid = [c for c in cards if not c.get("sidebar") and not c.get("in_section")]

    def reading_order(c):
        band = int(c["w"]) >= 12
        return (band, int(c["x"]), int(c["y"]))

    reading = sorted(grid, key=reading_order)
    assert [c["id"] for c in reading] == [c["id"] for c in grid]
