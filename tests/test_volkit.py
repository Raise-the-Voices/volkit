"""VolKit's own cards: the component, and the stylesheet it carries.

The cards are published: another app can mount them. So they bring their own
styles with them, and a page that loads only the component still sees them as
they should. The page's own stylesheet is for the page.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EMBED = ROOT / "dashboard" / "static" / "embed"
VOLKIT_JS = EMBED / "volkit.js"
VOLKIT_CSS = EMBED / "volkit.css"
PAGE_CSS = ROOT / "dashboard" / "static" / "dashboard.css"

QUOTED = re.compile(r"'([a-z][a-z0-9-]*(?: [a-z][a-z0-9-]*)*)'")


def classes_the_component_uses():
    """The classes the component puts on the page."""
    names = set()
    for group in QUOTED.findall(VOLKIT_JS.read_text()):
        if group.startswith("gs-") or group == "badge":
            names.update(group.split())
    return names


def test_every_class_the_component_uses_is_styled_in_its_own_stylesheet():
    css = VOLKIT_CSS.read_text()
    for name in classes_the_component_uses():
        assert re.search(r"\.%s(?![\w-])" % name, css), f"{name} is not styled in volkit.css"


def test_every_rule_in_the_stylesheet_is_a_card_of_ours():
    """The cards carry their own rules; they do not restyle the page around them."""
    css = re.sub(r"/\*.*?\*/", "", VOLKIT_CSS.read_text(), flags=re.S)
    for group in re.findall(r"([^{}]+)\{", css):
        for part in group.split(","):
            first = part.strip().split()[0]
            assert first.startswith("volkit-") or first.startswith(".gs-") or first == ".badge", \
                f"{part.strip()} styles something that is not one of our cards"


def test_the_page_stylesheet_does_not_style_the_cards():
    """One rule, one place: the cards' rules are in the cards' stylesheet."""
    css = PAGE_CSS.read_text()
    for name in classes_the_component_uses():
        assert not re.search(r"\.%s(?![\w-])" % name, css), f"{name} is styled in dashboard.css too"


def test_the_component_brings_its_stylesheet():
    """A page that loads only the script still gets the cards' styles."""
    js = VOLKIT_JS.read_text()
    assert VOLKIT_CSS.is_file()
    assert "volkit.css" in js
    assert "rel = 'stylesheet'" in js
