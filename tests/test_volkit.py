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


def rule_selectors(css):
    """The stylesheet's rules, as their selector lists. A media query wraps
    rules; it is not one of them. A keyframes block holds stops, not selectors,
    so what is inside it is not a rule either."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"@keyframes\s+[\w-]+\s*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css)
    return [" ".join(selector.split())
            for selector in re.findall(r"([^{}]*)\{", css)
            if selector.strip() and not selector.strip().startswith("@")]


def test_every_rule_in_the_stylesheet_is_a_card_of_ours():
    """The cards carry their own rules; they do not restyle the page around them."""
    for group in rule_selectors(VOLKIT_CSS.read_text()):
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


def test_the_checklist_folds_away_on_a_narrow_screen():
    """There the card stands above everything else, and an open list pushes the
    rest of the page down. A button opens it there, and only there."""
    css = VOLKIT_CSS.read_text()
    assert "@media (max-width: 760px)" in css, "the checklist never folds away"
    assert ".gs-toggle { display: none" in css, "the button is on every screen"
    assert "volkit-getting-started:not(.gs-open) > *" in css
    js = VOLKIT_JS.read_text()
    assert "host.classList.toggle('gs-open')" in js, "the button opens nothing"


def test_the_tree_is_a_mark_and_not_a_second_list():
    """The tree says what the count in the card's heading says, in a shape the
    eye takes in at a glance. It carries no words of its own, so a screen
    reader is not given less than one who can see."""
    js = VOLKIT_JS.read_text()
    assert "gs-tree" in js, "the card has no tree"
    assert "aria-hidden" in js, "the tree is read out"
    # The list of steps is still there: the tree echoes it, it does not
    # replace it.
    assert "gs-list" in js
    assert "gs-step" in js


def test_the_tree_folds_away_with_the_list():
    """On a narrow screen the checklist folds away. The tree is part of the
    card's body, so it folds with it."""
    css = VOLKIT_CSS.read_text()
    assert "volkit-getting-started:not(.gs-open) > *" in css


def test_the_tree_is_not_a_withered_tree():
    """A tree that looks dead until it is finished makes a new volunteer feel
    bad about their first day. The leaf of a step that is not done is a bud:
    quiet, but not dead."""
    css = VOLKIT_CSS.read_text()
    leaf = re.search(r"\.gs-tree-leaf\s*\{([^}]*)\}", css)
    assert leaf, "the tree has no leaf"
    done = re.search(r"\.gs-tree-slot-done \.gs-tree-leaf\s*\{([^}]*)\}", css)
    assert done, "a leaf of a step that is done looks the same as a bud"
    # The bud is the theme's own quiet colour, not the theme's warning.
    assert "--theme-ok" not in leaf.group(1), "a bud is coloured as if it were grown"
    assert "--theme-warn" not in leaf.group(1), "a bud looks like a warning"
    assert "--theme-bad" not in leaf.group(1), "a bud looks like a failure"
    assert "--theme-tree-leaf" in done.group(1), "a grown leaf is not the theme's own green"


def test_the_tree_grows_and_stops_when_the_motion_is_off():
    """A leaf opens when its step is done. The motion off: the tree still says
    what it says, it just does not grow."""
    css = VOLKIT_CSS.read_text()
    leaf = re.search(r"\.gs-tree-leaf\s*\{([^}]*)\}", css)
    assert "transition" in leaf.group(1), "the leaf does not grow"
    assert "--theme-duration-grow" in leaf.group(1), "the leaf grows at a time of its own"
    assert "prefers-reduced-motion: reduce" in css, "the tree moves even when the motion is off"


def test_the_plant_stands_on_the_ground():
    """A plant with no ground under it reads as a globe. The mock draws the line
    of ground, and so does this."""
    css = VOLKIT_CSS.read_text()
    plant = re.search(r"(?<![\w-])\.gs-sprout\s*\{([^}]*)\}", css)
    assert plant, "the tree has no plant"
    assert "linear-gradient" in plant.group(1), "the plant has no stem and no ground"
    assert "color-mix" in plant.group(1), "the ground is a second colour of its own"


def test_the_certificate_carries_the_same_plant_as_the_tree():
    """The mark of a certificate that is not earned is the plant the tree gives
    a step that is not done, and it is the tree's own green: the certificate is
    part of the same growing thing."""
    css = VOLKIT_CSS.read_text()
    seal = re.search(r"\.gs-seal\.gs-sprout\s*\{([^}]*)\}", css)
    assert seal, "the certificate carries no plant"
    assert "--theme-tree-leaf" in seal.group(1), \
        "the certificate's plant is not the tree's own green"


def test_the_tick_covers_the_plant_it_is_under():
    """The plant is taller than the leaf. The tick is laid over both, so a
    click on the plant is a click on the tick, and never on the step below."""
    css = VOLKIT_CSS.read_text()
    box = re.search(r"\.gs-box\s*\{([^}]*)\}", css)
    assert box, "there is no tick"
    assert "--theme-shape-tree-sprout-h" in box.group(1), \
        "the tick does not cover the plant"


def test_the_leaf_is_the_mocks_leaf():
    """The mock's leaf is an upright teardrop: pointed at the top, widest a
    little below it, its spine straight down the middle. border-radius cannot
    draw that shape, so the leaf is cut out with a polygon."""
    css = VOLKIT_CSS.read_text()
    done = re.search(r"\.gs-tree-slot-done \.gs-tree-leaf\s*\{([^}]*)\}", css)
    assert done, "a grown leaf has no rule of its own"
    assert "clip-path" in done.group(1), "the leaf is not the mock's leaf"


def test_the_plant_is_the_mocks_plant():
    """The mock's plant is twelve wide and twelve tall, measured off its own
    pixels: the ground is its bottom edge, the stem stands on the ground, and
    the leaves open above the stem's top. Every part is inside that box."""
    css = VOLKIT_CSS.read_text()
    theme = (ROOT / "dashboard" / "static" / "embed" / "theme.css").read_text()

    def token(name):
        found = re.search(rf"{re.escape(name)}\s*:\s*([^;]+);", theme)
        assert found, f"the theme has no {name}"
        return float(found.group(1).strip().replace("px", ""))

    sprout_w = token("--theme-shape-tree-sprout-w")
    sprout_h = token("--theme-shape-tree-sprout-h")
    stem_w = token("--theme-shape-tree-stem")
    stem_h = token("--theme-shape-tree-sprout-stem-h")
    ground_w = token("--theme-shape-tree-ground-w")
    ground_h = token("--theme-shape-tree-ground-h")
    leaf_h = token("--theme-shape-tree-sprout-leaf-h")

    assert (sprout_w, sprout_h) == (12, 12), \
        f"the plant is {sprout_w} by {sprout_h}, the mock's is 12 by 12"
    assert ground_w == 12, f"the ground is {ground_w} wide, the mock's is 12"
    assert ground_h == 2, f"the ground is {ground_h} tall, the mock's is 2"
    assert stem_w == 2, f"the stem is {stem_w} wide, the mock's is 2"

    # The stem stands on the ground: it fills the ground's height and the
    # stem's own, at the bottom of the plant's box.
    assert ground_h + stem_h <= sprout_h, "the stem runs below the plant's box"

    # The leaves open above the stem's top, and stay inside the box.
    leaf_bottom = ground_h + stem_h
    assert leaf_bottom + leaf_h <= sprout_h, "the leaves run above the plant's box"

    # And the leaves are drawn from that same height, so they sit on the stem.
    leaf_rule = re.search(r"\.gs-sprout::before,\s*\n?.*?\.gs-sprout::after\s*\{([^}]*)\}", css)
    assert leaf_rule, "the plant has no leaves"
    placed = re.search(r"bottom:\s*(calc\(.*?\))\s*;", leaf_rule.group(1))
    assert placed, "the leaves are not placed on the stem"
    assert "--theme-shape-tree-sprout-stem-h" in placed.group(1) \
        and "--theme-shape-tree-ground-h" in placed.group(1), \
        "the leaves do not sit on the top of the stem"
