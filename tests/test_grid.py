"""The grid: its parts, its stylesheet, and the rules it has to keep.

The component is JavaScript, so these are the checks that can be made on the
files themselves: the page brings the script and the stylesheet, the rules
grid/styles.js keeps inline are the ones grid.css has, and the classes the
script puts on the grid element are styled as the grid element and not as
something below it. The one part that is run is the arrangement's own rules:
they are pure, so node can be asked.
"""

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EMBED = ROOT / "dashboard" / "static" / "embed"
GRID = EMBED / "grid"
GRID_JS = EMBED / "grid.js"
GRID_CSS = GRID / "grid.css"

PARTS = [
    "element.js",
    "state.js",
    "api.js",
    "toolbar.js",
    "add-menu.js",
    "tabs.js",
    "card.js",
    "watchers.js",
    "dom.js",
    "styles.js",
]


def rules(css):
    """The rules of a stylesheet, as (selector, declarations), whitespace collapsed."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [(" ".join(selector.split()), " ".join(declarations.split()))
            for selector, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


def fallback_rules():
    """The rules grid/styles.js keeps inline, for a page without grid.css."""
    js = (GRID / "styles.js").read_text()
    block = re.search(r"var FALLBACK_CSS = \[(.*?)\]\.join", js, re.S)
    assert block, "styles.js keeps no FALLBACK_CSS"
    return rules("\n".join(re.findall(r"'([^']*)'", block.group(1))))


def test_the_dashboard_page_brings_the_grid_and_its_styles(client, person):
    client.force_login(person)
    body = client.get("/").content.decode()
    assert '<link rel="stylesheet" href="/static/embed/grid/grid.css">' in body
    assert '<script src="/static/embed/grid.js" defer></script>' in body
    assert '<dashboard-grid data-up="http://testserver" data-dashboard="home">' in body


def test_the_published_file_is_the_door_to_the_parts():
    """Another app mounts the grid by loading one URL, so that URL stays one file
    and it loads the parts."""
    entry = GRID_JS.read_text()
    assert "grid/element.js" in entry
    for part in PARTS:
        assert (GRID / part).exists(), f"{part} is missing"


def test_every_fallback_rule_is_in_the_stylesheet():
    """styles.js keeps a copy of the layout rules, for a page without grid.css.
    The two copies must not drift apart."""
    have = rules(GRID_CSS.read_text())
    for selector, declarations in fallback_rules():
        # The copy is written with :where(), so the stylesheet always wins.
        selector = selector.replace(":where(dashboard-grid)", "dashboard-grid")
        assert (selector, declarations) in have, f"{selector} is not in grid.css"


def test_the_classes_on_the_grid_element_are_styled_as_the_grid_element():
    """bg-narrow, bg-one and bg-static go on the <dashboard-grid> element itself.
    A stylesheet that looks for them below it never matches, and the mode it
    styles never happens."""
    css = GRID_CSS.read_text()
    classes = re.findall(r"this\.classList\.toggle\('(bg-[a-z-]+)'", (GRID / "element.js").read_text())
    assert classes, "the script puts no class on the grid element"
    for name in classes:
        assert re.search(r"dashboard-grid\.%s(?![\w-])" % name, css), f"{name} is not styled"
        assert not re.search(r"dashboard-grid \.%s(?![\w-])" % name, css), \
            f"{name} is styled as something below the grid element"


def referenced(text):
    """The files a script reaches for, by name."""
    return {Path(p).name for p in re.findall(r"'([^']+\.js)'", text)}


def test_no_part_is_left_orphaned():
    """Every part is imported by another part, or by the door. A part nothing
    imports is dead code that still looks like part of the grid."""
    parts = {p.name for p in GRID.glob("*.js")}
    reached = referenced(GRID_JS.read_text())
    for p in GRID.glob("*.js"):
        reached |= referenced(p.read_text())
    assert parts <= reached, f"imported by nothing: {sorted(parts - reached)}"


def test_the_controls_go_in_the_place_the_page_marks():
    """The page may give the row of controls a row of its own, beside its
    heading: it marks the place with data-grid-tools, and the grid puts them
    there. Without a place, they stay at the top of the grid."""
    element = (GRID / "element.js").read_text()
    assert "[data-grid-tools]" in element, "the grid does not look for the page's place"
    assert "slot.appendChild(this.toolbar.el)" in element, "the controls stay in the grid"


def test_the_door_names_every_part():
    """The door's comment is the list of the parts. It is kept true."""
    door = GRID_JS.read_text()
    for p in GRID.glob("*.js"):
        assert p.name in door, f"{p.name} is not named in the door"


def test_the_grid_puts_a_card_where_the_file_says():
    """The dashboard file says where a card sits: the column and the row. That
    place is the card's default, and a card that says nothing is packed after
    the ones that do."""
    script = (
        "import { defaults } from './dashboard/static/embed/grid/state.js';\n"
        "console.log(JSON.stringify(defaults([\n"
        "  { id: 'a', x: 0, y: 0, w: 8 },\n"
        "  { id: 'b', x: 8, y: 0, w: 4 },\n"
        "  { id: 'c', x: 0, y: 1, w: 8 },\n"
        "  { id: 'd', w: 4 },\n"
        "])));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    assert got["a"] == {"x": 0, "y": 0, "w": 8}, "a card is not where the file says"
    assert got["b"] == {"x": 8, "y": 0, "w": 4}, "a card is not where the file says"
    assert got["c"] == {"x": 0, "y": 1, "w": 8}, "a card is not where the file says"
    assert got["d"] == {"x": 0, "y": 2, "w": 4}, "a card that says nothing is not packed after the rest"


def test_a_narrow_screen_reads_the_columns_in_turn():
    """On a phone the cards are one column: the middle column first, from the
    top, then the narrow column beside it."""
    script = (
        "import { LayoutState } from './dashboard/static/embed/grid/state.js';\n"
        "const s = new LayoutState([\n"
        "  { id: 'tasks', x: 0, y: 0, w: 8 },\n"
        "  { id: 'articles', x: 8, y: 0, w: 4 },\n"
        "  { id: 'cases', x: 0, y: 1, w: 8 },\n"
        "]);\n"
        "const nodes = [\n"
        "  { id: 'tasks', x: 0, y: 0 },\n"
        "  { id: 'articles', x: 8, y: 0 },\n"
        "  { id: 'cases', x: 0, y: 1 },\n"
        "];\n"
        "console.log(JSON.stringify(s.order(nodes, true)));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["tasks", "cases", "articles"], \
        "a phone does not read the columns in turn"
