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
    "notice.js",
    "watchers.js",
    "frames.js",
    "settle.js",
    "entrance.js",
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


def test_the_dashboard_page_brings_the_grid_and_its_styles(client, started):
    client.force_login(started)
    body = client.get("/").content.decode()
    assert '<link rel="stylesheet" href="/static/embed/grid/grid.css">' in body
    assert '<script src="/static/embed/grid.js" defer></script>' in body
    assert '<dashboard-grid data-up="http://testserver" data-dashboard="home" data-state="pending">' in body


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


def test_the_grid_does_its_work_on_a_frame():
    """The cards come at different moments, as their data arrives, and each one
    that arrives changes what the grid should show. Packing the grid for each
    of them packs it and repacks it many times over, and the page moves under
    the person's eye while they watch it.

    So the grid asks for a frame instead: the work is done once, on the next
    frame, however many cards arrive together."""
    element = (GRID / "element.js").read_text()
    assert "this.reveal.ask()" in element, "the grid packs the cards straight away"
    assert "this.rows.ask()" in element, "the grid measures the rows straight away"
    # The card that arrives asks for the work; it does not do it there and then.
    sync = element.split("syncCard(c) {")[1].split("}")[0]
    assert "relayout()" not in sync, "the grid packs the cards straight away"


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


def test_a_band_whose_name_the_card_carries_takes_no_row():
    """A band whose name is carried by one of its own cards takes no row.

    The card says the name, in its own heading row. A row of the grid saying
    it again would be an empty row above the band, and the cards of the band
    would have to stand clear of it — which they cannot do while their data is
    still coming, and their heights are still changing.

    The band still holds the cards of its band together: it is the band, and
    the grid needs to know which cards belong to it."""
    script = (
        "import { takesRow } from './dashboard/static/embed/grid/state.js';\n"
        "console.log(JSON.stringify([\n"
        "  takesRow({ id: 'band-next', w: 12, band: true, titled: true }),\n"
        "  takesRow({ id: 'band-cases', w: 12, band: true }),\n"
        "  takesRow({ id: 'cases', w: 7 }),\n"
        "]));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    titled, plain, card = json.loads(out.stdout)
    assert titled is False, "a band whose name the card carries takes a row of its own"
    assert plain is True, "a band that says its own name takes no row"
    assert card is True, "an ordinary card takes no row"


def test_a_band_heading_stands_above_the_cards_it_heads():
    """A band heading is a row of its own, above the cards of the band.

    The heading takes the row of the band's own first card, and it is put half
    a row above it, so it sorts before the cards of the band. It is the band's
    first card and not its last: a band whose cards take two rows would
    otherwise put its heading on the row of the cards it heads."""
    script = (
        "import { defaults } from './dashboard/static/embed/grid/state.js';\n"
        "console.log(JSON.stringify(defaults([\n"
        "  { id: 'band-one', w: 12, band: true, bandId: 'band-one' },\n"
        "  { id: 'a', w: 7, bandId: 'band-one' },\n"
        "  { id: 'b', w: 5, bandId: 'band-one' },\n"
        "  { id: 'c', w: 6, bandId: 'band-one' },\n"
        "  { id: 'd', w: 6, bandId: 'band-one' },\n"
        "])));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    # The band heading is packed in a row of its own, and the cards of the band
    # come under it.
    assert got["band-one"]["y"] == got["a"]["y"], \
        "the heading does not stand in the row of the band's first card"
    assert got["a"]["y"] < got["c"]["y"], "the band's second row of cards is not under the first"


def test_a_band_heading_is_not_on_the_row_of_the_cards_it_heads():
    """The heading is a row of its own: it does not share a row with the cards
    it heads, or the grid would stack the one on the other."""
    script = (
        "import { LayoutState } from './dashboard/static/embed/grid/state.js';\n"
        "const s = new LayoutState([\n"
        "  { id: 'band-one', w: 12, band: true, bandId: 'band-one' },\n"
        "  { id: 'a', w: 7, bandId: 'band-one' },\n"
        "  { id: 'b', w: 5, bandId: 'band-one' },\n"
        "  { id: 'c', w: 6, bandId: 'band-one' },\n"
        "  { id: 'd', w: 6, bandId: 'band-one' },\n"
        "]);\n"
        "console.log(JSON.stringify([\n"
        "  s.intended('band-one'),\n"
        "  s.intended('a'),\n"
        "  s.intended('c'),\n"
        "]));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    head, first, second = json.loads(out.stdout)
    assert head["y"] < first["y"], "the heading is not above the cards it heads"
    assert first["y"] < second["y"], "the band's second row of cards is not under the first"
    assert head["w"] == 12 and head["x"] == 0, "the heading does not keep the whole width"


def test_the_cards_of_a_row_are_the_same_height():
    """The cards of a row are read across, so they are one band: each is as
    high as the tallest card of its row, and the row under it starts under
    that."""
    script = (
        "import { rows } from './dashboard/static/embed/grid/state.js';\n"
        "console.log(JSON.stringify(rows([\n"
        "  { id: 'next', row: 0 },\n"
        "  { id: 'certificates', row: 0 },\n"
        "  { id: 'cases', row: 1 },\n"
        "  { id: 'team', row: 1 },\n"
        "], { next: 40, certificates: 12, cases: 30, team: 20 })));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    assert got["0"]["cards"] == ["next", "certificates"], "the row is not the one the file says"
    assert got["0"]["height"] == 40, "the row is not as high as its tallest card"
    assert got["1"]["cards"] == ["cases", "team"], "the row is not the one the file says"
    assert got["1"]["height"] == 30, "the row is not as high as its tallest card"


def test_a_missing_card_leaves_a_hole_beside_the_row():
    """The grid packs each column on its own: a card slides up until it meets
    the card above it in its own column. A card that is missing leaves a hole,
    and the card below the hole slides up into it: the row under that one is
    then beside the wrong card. So the hole is found and held."""
    script = (
        "import { holes } from './dashboard/static/embed/grid/state.js';\n"
        "const cards = [\n"
        "  { id: 'next', row: 0, x: 0, w: 7 },\n"
        "  { id: 'certificates', row: 0, x: 7, w: 5 },\n"
        "  { id: 'cases', row: 1, x: 0, w: 7 },\n"
        "  { id: 'team', row: 1, x: 7, w: 5 },\n"
        "  { id: 'amplify', row: 2, x: 0, w: 7 },\n"
        "  { id: 'ask', row: 2, x: 7, w: 5 },\n"
        "];\n"
        "console.log(JSON.stringify(holes(cards, ['next', 'certificates', 'cases', 'amplify', 'ask'])));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    assert list(got) == ["team"], f"the hole is not the one the file says: {got}"
    assert got["team"]["row"] == 1, "the hole is not in the row the file says"
    assert got["team"]["x"] == 7, "the hole is not in the column the file says"


def test_a_hole_stands_where_the_card_would_have_stood():
    """The hole takes the place of the card that is missing: under the row
    above it, in its own column."""
    script = (
        "import { holes, holeTops } from './dashboard/static/embed/grid/state.js';\n"
        "const cards = [\n"
        "  { id: 'next', row: 0, x: 0, w: 7 },\n"
        "  { id: 'certificates', row: 0, x: 7, w: 5 },\n"
        "  { id: 'cases', row: 1, x: 0, w: 7 },\n"
        "  { id: 'team', row: 1, x: 7, w: 5 },\n"
        "  { id: 'amplify', row: 2, x: 0, w: 7 },\n"
        "  { id: 'ask', row: 2, x: 7, w: 5 },\n"
        "];\n"
        "const want = holes(cards, ['next', 'certificates', 'cases', 'amplify', 'ask']);\n"
        "holeTops(want, cards, { 0: 81, 1: 45, 2: 67 });\n"
        "console.log(JSON.stringify(want));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    assert got["team"]["top"] == 81, (
        f"the hole is not under the row above it: {got['team']['top']}")


def test_a_band_heading_keeps_the_room_of_its_own_name():
    """A band heading is on a row of its own, but it is not a card alone: it
    heads the row below it, and it holds the room of its own name. So it keeps
    the height it was measured at, and does not drift when the cards of its
    band come and go.

    A card that is on a row of its own for another reason has no row to be the
    height of: it is a card, and its height is its own."""
    script = (
        "import { rows, rowFloor } from './dashboard/static/embed/grid/state.js';\n"
        "const groups = rows([\n"
        "  { id: 'band-cases', row: 2.5, band: true },\n"
        "  { id: 'cases', row: 3 },\n"
        "  { id: 'team', row: 3 },\n"
        "  { id: 'team-note', row: 4 },\n"
        "], { 'band-cases': 6, cases: 30, team: 20, 'team-note': 12 });\n"
        "console.log(JSON.stringify([\n"
        "  rowFloor(groups['2.5'], false),\n"
        "  rowFloor(groups['3'], false),\n"
        "  rowFloor(groups['4'], false),\n"
        "]));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    heading, row, alone = json.loads(out.stdout)
    assert heading == 6, "the band heading does not keep the room of its own name"
    assert row == 30, "the row is not as high as its tallest card"
    assert alone is None, "a card on a row of its own has a row to be the height of"


def test_a_row_whose_cards_are_all_still_coming_keeps_the_room_it_had():
    """A row whose cards are all still coming has no card to measure, and it
    is still that high: the height its cards say they will be, or the height
    the row was measured at before.

    Without that, the row under it slides up into the empty row, and the band
    heading above it is left with the next band's cards underneath it."""
    script = (
        "import { rows, rowHeights } from './dashboard/static/embed/grid/state.js';\n"
        "const groups = rows([\n"
        "  { id: 'band-cases', row: 2.5, band: true },\n"
        "  { id: 'band-next', row: 4.5, band: true },\n"
        "], { 'band-cases': 6, 'band-next': 6 });\n"
        "const wanted = [\n"
        "  { id: 'band-cases', row: 2.5 },\n"
        "  { id: 'cases', row: 3 },\n"
        "  { id: 'team', row: 3 },\n"
        "  { id: 'band-next', row: 4.5 },\n"
        "  { id: 'amplify', row: 5 },\n"
        "];\n"
        "console.log(JSON.stringify(rowHeights(groups, wanted,\n"
        "  { cases: 30, team: 30, amplify: 12 },\n"
        "  { 3: 24 })));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    assert got["3"] == 30, "the row that is still coming does not keep its room"
    assert got["5"] == 12, "the row that is still coming does not keep its room"


def test_a_row_that_was_measured_before_keeps_that_height():
    """A card that says nothing of what it will be does not stop the row from
    keeping the height it had: the row was seen once, and it is still that
    high."""
    script = (
        "import { rows, rowHeights } from './dashboard/static/embed/grid/state.js';\n"
        "const groups = rows([], {});\n"
        "const wanted = [ { id: 'cases', row: 3 } ];\n"
        "console.log(JSON.stringify(rowHeights(groups, wanted, {}, { 3: 24 })));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout)["3"] == 24, "the row does not keep the height it had"


def test_the_margin_outside_a_card_counts_towards_its_row():
    """A card that carries its own margin outside it — a band heading does — is
    drawn that much lower than the row it was given. A row that was measured
    without the margin is that much too short for it, and the card below would
    stand where the band's own room is: the two would overlap."""
    script = (
        "import { cells } from './dashboard/static/embed/grid/state.js';\n"
        "console.log(JSON.stringify([\n"
        "  cells(120, 8, 20, 0),\n"
        "  cells(120, 8, 20, 24),\n"
        "]));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    without, with_margin = json.loads(out.stdout)
    assert without == 18, "the height of a card is not in whole cells"
    assert with_margin == 21, "the margin outside the card does not count"


def test_a_narrow_screen_reads_the_rows_as_pairs():
    """On a phone the cards are one column. The two cards of a row are read
    across, one after the other, so the phone reads the same pairs the wide
    screen reads side by side."""
    script = (
        "import { LayoutState } from './dashboard/static/embed/grid/state.js';\n"
        "const s = new LayoutState([\n"
        "  { id: 'tasks', x: 0, y: 0, w: 8 },\n"
        "  { id: 'articles', x: 8, y: 0, w: 4 },\n"
        "  { id: 'cases', x: 0, y: 1, w: 8 },\n"
        "  { id: 'team', x: 8, y: 1, w: 4 },\n"
        "]);\n"
        "const nodes = [\n"
        "  { id: 'tasks', x: 0, y: 0 },\n"
        "  { id: 'articles', x: 8, y: 0 },\n"
        "  { id: 'cases', x: 0, y: 1 },\n"
        "  { id: 'team', x: 8, y: 1 },\n"
        "];\n"
        "console.log(JSON.stringify(s.order(nodes, true)));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["tasks", "articles", "cases", "team"], \
        "a phone does not read the rows as pairs"


def test_a_wide_screen_reads_the_columns_in_turn():
    """On a wide screen the grid's own rows are the rows, so the left column
    reads down, then the one beside it."""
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
        "console.log(JSON.stringify(s.order(nodes, false)));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["tasks", "cases", "articles"], \
        "a wide screen does not read the columns in turn"


def test_a_narrow_screen_reads_each_band_under_its_own_name():
    """On a phone the band is a stack: the name of the band comes first, then
    the cards under it, and the next band follows. The names of all the bands
    do not gather at the top of the page, away from the cards they head."""
    script = (
        "import { LayoutState } from './dashboard/static/embed/grid/state.js';\n"
        "const s = new LayoutState([\n"
        "  { id: 'band-one', w: 12, band: true, bandId: 'band-one' },\n"
        "  { id: 'a', w: 7, bandId: 'band-one' },\n"
        "  { id: 'b', w: 5, bandId: 'band-one' },\n"
        "  { id: 'band-two', w: 12, band: true, bandId: 'band-two' },\n"
        "  { id: 'c', w: 7, bandId: 'band-two' },\n"
        "  { id: 'd', w: 5, bandId: 'band-two' },\n"
        "]);\n"
        "const nodes = [\n"
        "  { id: 'band-one', x: 0, y: 0, w: 12 },\n"
        "  { id: 'a', x: 0, y: 0, w: 7 },\n"
        "  { id: 'b', x: 7, y: 0, w: 5 },\n"
        "  { id: 'band-two', x: 0, y: 0, w: 12 },\n"
        "  { id: 'c', x: 0, y: 0, w: 7 },\n"
        "  { id: 'd', x: 7, y: 0, w: 5 },\n"
        "];\n"
        "console.log(JSON.stringify(s.order(nodes, true)));\n"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [
        "band-one", "a", "b", "band-two", "c", "d",
    ], "a phone does not read each band under its own name"


def method(source, name):
    """The body of one method of the element, up to the next one."""
    start = source.index("\n  %s(" % name)
    return source[start:source.index("\n  }\n", start)]


def test_hiding_a_card_is_said_with_the_way_back():
    """A card that is hidden says so, by name, and offers Undo. The words where
    the hidden cards wait are the ones on the control that brings them back."""
    element = (GRID / "element.js").read_text()
    hide = method(element, "hideCard")
    assert "this.notice.say(" in hide, "a hidden card is not said"
    assert "cardTitle(card)" in hide, "the card is not named"
    assert "self.unhideCard(id)" in hide, "there is no way back"
    hint = re.search(r"var HIDDEN_HINT = '([^']*)';", element).group(1)
    control = re.search(r"button\('([^']*)'", (GRID / "add-menu.js").read_text()).group(1)
    assert control in hint, "the hint names a control that is not there"


def test_the_way_back_is_saved_as_any_change_is():
    """Undo puts the card back where it was and saves it the way a drag is
    saved: the same PUT, and no place of its own made up for the card."""
    undo = method((GRID / "element.js").read_text(), "unhideCard")
    assert "this.put(this.state.saved)" in undo
    assert "defaultPos" not in undo and "delete this.state.saved.items" not in undo, \
        "the card is not put back where it was"


def test_another_change_takes_the_hidden_line_away():
    """Undo is the way back only while nothing else changed. Every change is
    saved through put(), and Reset through its own call."""
    element = (GRID / "element.js").read_text()
    assert "this.notice.clear()" in method(element, "put")
    assert "this.notice.clear()" in method(element, "reset")


def test_the_hidden_line_is_styled_from_the_theme():
    declared = dict(rules(GRID_CSS.read_text()))
    assert "position: fixed" in declared["dashboard-grid .bg-notice"]
    line = declared["dashboard-grid .bg-notice-line"]
    assert "var(--theme-surface" in line and "var(--theme-border" in line


def test_reset_is_asked_about_before_anything_is_thrown_away():
    """The question is the control's, so the element's reset() is reached only
    by a person who said yes: it has no other caller."""
    toolbar = (GRID / "toolbar.js").read_text()
    assert "if (window.confirm(RESET_QUESTION)) actions.reset();" in toolbar
    assert toolbar.count("actions.reset()") == 1
    element = (GRID / "element.js").read_text()
    assert element.count("self.reset()") == 1 and "this.reset()" not in element


def test_the_cards_line_up_with_the_page_s_edges():
    """GridStack leaves half a gap around every card. The page lets the grid out by the
    same half, read from the grid itself, so the two cannot come apart. One column and
    one card at a time have no such room: let out there, the cards would leave the page."""
    css = (EMBED.parent / "dashboard.css").read_text()
    rule = re.search(r"\.dash-cols > dashboard-grid:not\(\.bg-narrow, \.bg-one\) > \.grid-stack \{([^}]*)\}", css)
    assert rule, "the grid is not let out"
    for side in ("top", "right", "bottom", "left"):
        assert f"calc(var(--gs-item-margin-{side}, 0px) * -1)" in rule.group(1), side
    # The published stylesheet does not do it: a page with no room at its edges would
    # scroll sideways.
    assert "* -1" not in GRID_CSS.read_text()


def test_the_controls_are_above_the_let_out_grid():
    css = (EMBED.parent / "dashboard.css").read_text()
    assert ".dash-head { position: relative; z-index: 20;" in css


def test_a_card_titled_by_a_third_level_heading_has_its_handle_and_name():
    """A card of a band has an h3: it is what the card is dragged by and called."""
    js = (GRID / "card.js").read_text()
    assert "querySelector('.card-title, h2, h3')" in js
    assert "querySelector('.card-head, .card-header, h2, h3')" in js
