"""The "Cases that need a voice" section: the card on the page, and the
component that fills it.

The component is JavaScript, so its own rules are checked by a Node test that
runs the real file on a small DOM: tests/cases_component.test.mjs. The test
below runs it, so one command checks the whole thing.
"""

import json
import re
import subprocess
from pathlib import Path

import pytest
from django.test import override_settings

from dashboard import views

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
HOME = ROOT / "dashboards" / "home.json"
CASES_JS = STATIC / "cases.js"
CASES_TEMPLATE = ROOT / "dashboard" / "templates" / "dashboard" / "cases.html"


@pytest.fixture
def cases_there(monkeypatch):
    """The cases app says there are cases waiting for a voice.

    The server reads the cases before it writes the page, so that a card with
    nothing to show is never on the page. The read is stubbed here, so the test
    does not need the cases app to be up."""
    monkeypatch.setattr(views, "stale_cases",
                        lambda: [{"id": 1, "display_name": "A case"}])


@pytest.fixture(scope="module")
def component_tests():
    """The Node test of the component, run once."""
    result = subprocess.run(
        ["node", "--test", "tests/cases_component.test.mjs"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if result.returncode != 0:
        pytest.fail("the component's own tests failed:\n" + result.stdout + result.stderr)


# --- the section is on the page --------------------------------------------

@override_settings(VOLKIT_CASES_URL="https://cases.example")
def test_the_section_is_a_card_of_the_grid(client, started, cases_there):
    """It brings its own body, so it is a card of its own. Its name is on the
    rail above it, in the band's heading, so the card does not say it again."""
    client.force_login(started)
    body = client.get("/").content.decode()
    assert '<section class="card cases-section" data-card="cases"' in body
    assert '<h2 class="dash-band-title" id="band-cases-title">Cases that need a voice</h2>' in body
    assert '<h2 class="cases-heading" id="cases-heading">Cases that need a voice</h2>' not in body


@override_settings(VOLKIT_CASES_URL="https://cases.example")
def test_the_section_says_where_the_cases_come_from(client, started, cases_there):
    client.force_login(started)
    body = client.get("/").content.decode()
    assert "from the cases database, and who works them with you" in body


@override_settings(VOLKIT_CASES_URL="https://cases.example")
def test_the_section_says_what_a_report_does(client, started, cases_there):
    """The note under the list: what a report does for a case."""
    client.force_login(started)
    body = client.get("/").content.decode()
    assert "When a case goes quiet, it can surface as a volunteer task. Each report helps keep its story visible." in body


@override_settings(VOLKIT_CASES_URL="https://cases.example")
def test_the_section_is_not_on_the_page_when_there_are_no_cases(client, started):
    """The server reads the cases before it writes the page, so a card with
    nothing to show is never on the page: it does not flash a placeholder and
    then go."""
    client.force_login(started)
    body = client.get("/").content.decode()
    assert 'data-card="cases"' not in body
    assert "<volkit-cases" not in body


@override_settings(VOLKIT_CASES_URL="https://cases.example")
def test_the_section_is_on_the_page_when_there_are_cases(client, started, cases_there):
    client.force_login(started)
    body = client.get("/").content.decode()
    assert 'data-card="cases"' in body
    assert "<volkit-cases" in body


@override_settings(VOLKIT_CASES_URL="https://cases.example")
def test_the_element_asks_this_app_for_the_cases(client, started, cases_there):
    client.force_login(started)
    body = client.get("/").content.decode()
    assert '<volkit-cases data-up="http://testserver" data-skeleton="cases"></volkit-cases>' in body


def test_the_page_brings_the_component(client, started):
    client.force_login(started)
    body = client.get("/").content.decode()
    assert '<script src="/static/cases.js" defer></script>' in body


def test_the_section_is_off_when_the_cases_app_is_not_set(client, person, settings):
    """An unset setting means the card is off, not an error."""
    settings.VOLKIT_CASES_URL = ""
    client.force_login(person)
    assert 'data-card="cases"' not in client.get("/").content.decode()


# --- where the section sits ------------------------------------------------

def cards():
    """The home dashboard's cards."""
    return json.loads(HOME.read_text())["cards"]


def test_the_section_is_beside_the_tasks(client, person):
    """The cases take the wide side of their row, the team the narrow side."""
    card = next(c for c in cards() if c["id"] == "cases")
    assert card["w"] == 7


def test_the_section_sits_beside_the_tasks():
    """The tasks come first, the cases after them: a person reads the
    dashboard's top row from the left."""
    order = [c["id"] for c in cards()]
    assert order.index("do-this-next") < order.index("cases")


def test_the_top_row_of_the_dashboard_is_still_full():
    """A row that ends early leaves a hole, and a hole looks like something
    that went wrong. The sidebar is not a card of the grid: it has the
    page's own column, beside the grid."""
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
    js = CASES_JS.read_text()
    css = (STATIC / "dashboard.css").read_text()
    for name in ("cases-list", "cases-row", "cases-name", "cases-why", "cases-foot",
                 "cases-stale", "cases-actions", "cases-act", "cases-pager",
                 "cases-page-btn", "cases-range"):
        assert name in js, "%s is not used by the script" % name
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


def test_the_classes_the_section_s_own_file_uses_are_styled():
    """The heading, the line under it, and the note under the list: the section's
    own file puts them there."""
    template = CASES_TEMPLATE.read_text()
    css = (STATIC / "dashboard.css").read_text()
    for name in ("cases-section", "cases-head", "cases-heading", "cases-sub",
                 "cases-note"):
        assert name in template, "%s is not used by the section" % name
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


def test_the_staleness_colours_come_from_the_theme():
    """A case that needs attention says so in colour, and the colours are the
    theme's."""
    css = (STATIC / "dashboard.css").read_text()
    for name, token in ((".cases-stale-warn", "--theme-cases-warn"),
                        (".cases-stale-urgent", "--theme-cases-urgent")):
        decls = [d for s, d in rules(css) if s == name]
        assert decls, "%s has no rule" % name
        assert "var(%s)" % token in decls[0], "%s does not name %s" % (name, token)


def test_the_row_of_a_case_is_one_line_when_the_card_is_wide():
    """On a wide card the case's row is one line: the dot on the rail, the name,
    the status and where it is, the days since the last report, and the one thing
    a volunteer can do.

    Each part has a column of its own, so every case's days stand at the same
    edge and the eye reads down the column. The status takes the room that is
    left, with a floor of its own, so a longer status pushes nothing."""
    css = (STATIC / "dashboard.css").read_text()
    body = [b for h, b in blocks(css, "@container cases") if "(min-width:" in h][0]
    row = [d for s, d in rules(body) if s == ".cases-row"][0].replace(" ", "")
    assert "grid-template-columns:var(--theme-size-dot)" in row
    assert "minmax(var(--theme-width-cases-why),1fr)" in row
    assert row.count("auto") == 3, "the name, the days and the action keep their own size"
    base = [d for s, d in rules(css) if s == ".cases-row"][0].replace(" ", "")
    assert "display:grid" in base
    assert "column-gap:var(--theme-space-10)" in base
    # The type of the row's parts is the theme's, and it is the mock's.
    why = [d for s, d in rules(css) if s == ".cases-why"][0].replace(" ", "")
    assert "var(--theme-size-nav)" in why
    stale = [d for s, d in rules(css) if s == ".cases-stale"][0].replace(" ", "")
    assert "var(--theme-size-meta)" in stale
    name = [d for s, d in rules(css) if s == ".cases-name"][0].replace(" ", "")
    assert "var(--theme-size-row)" in name


def test_the_row_of_a_case_is_three_lines_when_the_card_is_narrow():
    """By default, and on any card too narrow for one line, the name has the
    first line with the dot, the status and where it is has the second, and the
    footer, the days and the action, has the third. The action stands at the end
    of its line, and drops to a line of its own when the days leave no room."""
    css = (STATIC / "dashboard.css").read_text()
    base = [d for s, d in rules(css) if s == ".cases-row"][0].replace(" ", "")
    assert "grid-template-columns:var(--theme-size-dot)minmax(0,1fr)" in base
    stacked = [d for s, d in rules(css) if s == ".cases-name, .cases-why, .cases-foot"]
    assert stacked and "grid-column: 2" in stacked[0], \
        "the name, the status and the footer do not share the second column"
    actions = [d for s, d in rules(css) if s == ".cases-actions"][0]
    assert "justify-content: flex-end" in actions
    assert "margin-inline-start: auto" in actions, "the action does not sit at the end of its line"


def test_no_size_or_colour_of_the_section_is_written_outside_the_theme():
    """The section's rules name the theme's values, and write none of their own."""
    css = (STATIC / "dashboard.css").read_text()
    for selector, declarations in rules(css):
        if "cases" not in selector:
            continue
        written = re.sub(r"var\([^)]*\)", "", declarations)
        assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", written), \
            "%s writes a colour" % selector
        assert not re.findall(r"\brgba?\(", written), \
            "%s writes an rgb colour" % selector
        assert not re.findall(r"\d*\.?\d+px", written), \
            "%s writes a size" % selector


# --- the component's own tests ---------------------------------------------

def test_the_component_does_what_a_person_needs(component_tests):
    """The component's own rules are checked by the Node test: the rows it
    shows, the button that opens the rest of the list, and the card hiding
    when there is nothing to show."""
    assert component_tests is None


# --- the row follows the card's width, not the window's ---------------------

ROW_CLASSES = (".cases-row", ".cases-name", ".cases-why", ".cases-foot",
               ".cases-stale", ".cases-actions", ".cases-act", ".cases-dot")


def blocks(css, at):
    """The bodies of the `at` blocks of a stylesheet (`@media`, `@container`)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    found = []
    for match in re.finditer(re.escape(at) + r"[^{]*\{", css):
        depth, i = 1, match.end()
        while i < len(css) and depth:
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        found.append((match.group(0), css[match.end():i - 1]))
    return found


def test_the_section_is_a_named_size_container():
    """The card asks itself how wide it is: the row reads the card, not the
    window, because the card is seven of the grid's twelve columns."""
    css = (STATIC / "dashboard.css").read_text()
    decls = [d for s, d in rules(css) if s == ".cases-section"]
    assert decls, ".cases-section has no rule"
    assert "container-type: inline-size" in decls[0]
    assert "container-name: cases" in decls[0]


def test_the_row_is_one_line_only_when_the_card_is_wide():
    """One grid line, a column for each part, inside a container rule that reads
    the card; by default the row is the narrow, three-line layout."""
    css = (STATIC / "dashboard.css").read_text()
    wide = [body for head, body in blocks(css, "@container cases") if "(min-width:" in head]
    assert len(wide) == 1, "one container rule for the case row"
    row = [d for s, d in rules(wide[0]) if s == ".cases-row"][0]
    assert "grid-template-columns: var(--theme-size-dot) minmax(0, auto)" in row
    foot = [d for s, d in rules(wide[0]) if s == ".cases-foot"][0]
    assert "display: contents" in foot
    base = [d for s, d in rules(re.sub(r"@container[^{]*\{.*?\}\s*\}", "", css, flags=re.S))
            if s == ".cases-row"][0]
    assert "grid-template-columns: var(--theme-size-dot) minmax(0, 1fr)" in base


def test_no_rule_for_the_row_reads_the_window():
    """A viewport rule breaks the row at the wrong moment: the card is narrower
    than the window by a different amount at every width."""
    css = (STATIC / "dashboard.css").read_text()
    for head, body in blocks(css, "@media"):
        if "width" not in head:
            continue  # reduced motion and the like do not lay anything out
        for selector, _ in rules(body):
            for part in selector.split(","):
                assert not any(part.strip().startswith(c) for c in ROW_CLASSES), (
                    "%s is set by %s" % (part.strip(), head.strip()))


def test_the_footer_keeps_the_action_under_the_days_when_they_do_not_fit():
    css = (STATIC / "dashboard.css").read_text()
    foot = [d for s, d in rules(css) if s == ".cases-foot"]
    assert foot and "display: flex" in foot[0] and "flex-wrap: wrap" in foot[0]


def test_the_name_and_the_status_wrap_and_nothing_is_cut():
    css = (STATIC / "dashboard.css").read_text()
    for name in (".cases-name", ".cases-why"):
        decls = [d for s, d in rules(css) if s == name][0]
        assert "overflow-wrap: anywhere" in decls, name
        assert "white-space: nowrap" not in decls, name
    for selector, decls in rules(css):
        if selector.startswith(".cases-"):
            assert "text-overflow" not in decls, selector


# --- the pager --------------------------------------------------------------

PAGER_CLASSES = (".cases-pager", ".cases-range", ".cases-page-btn")


def test_the_list_is_paged_six_at_a_time_by_one_constant():
    js = CASES_JS.read_text()
    assert re.search(r"^  var PAGE = 6;$", js, flags=re.M), "the page size is not one constant"
    assert "VISIBLE" not in js


def test_the_read_more_button_is_gone_from_the_cases_card():
    """The list is paged, not opened: no button, no hidden rest."""
    js = CASES_JS.read_text()
    css = (STATIC / "dashboard.css").read_text()
    for gone in ("cases-more", "Read more", "moreButton", "vk-list-rest", "vk-list-rows"):
        assert gone not in js, "%s is still in cases.js" % gone
    assert "cases-more" not in css, "a .cases-more rule is still styled"


def test_nothing_else_uses_the_cases_read_more_class():
    """The class goes only if no one else reads it."""
    for path in (ROOT / "dashboard").rglob("*"):
        if path.is_file() and path.suffix in {".js", ".css", ".html", ".py", ".mjs"}:
            assert "cases-more" not in path.read_text(), "%s still names cases-more" % path


def test_the_pager_is_styled_with_the_theme_only():
    css = (STATIC / "dashboard.css").read_text()
    for name in PAGER_CLASSES:
        decls = [d for s, d in rules(css) if s.split(":")[0] == name]
        assert decls, "%s has no rule" % name
        for d in decls:
            written = re.sub(r"var\([^)]*\)", "", d)
            assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", written), "%s writes a colour" % name
            assert not re.findall(r"\brgba?\(", written), "%s writes a colour" % name
            assert not re.findall(r"\d*\.?\d+(?:px|rem|em)\b", written), "%s writes a size" % name


def test_the_buttons_have_the_look_of_the_other_text_buttons_and_a_finger_s_height():
    css = (STATIC / "dashboard.css").read_text()
    button = [d for s, d in rules(css) if s == ".cases-page-btn"][0]
    for part in ("color: var(--theme-accent-deep)", "border: var(--theme-hairline) solid var(--theme-border-strong)",
                 "border-radius: var(--theme-radius)", "var(--theme-size-control)",
                 "min-height: var(--theme-space-44)"):
        assert part in button, part
    assert [d for s, d in rules(css) if s == ".cases-page-btn:focus-visible"], "no focus ring"
    assert "--theme-accent" in [d for s, d in rules(css) if s == ".cases-page-btn:hover:not(:disabled)"][0]
    disabled = [d for s, d in rules(css) if s == ".cases-page-btn:disabled"][0]
    assert "color: var(--theme-muted)" in disabled


def test_the_range_takes_its_own_line_when_the_card_is_too_narrow_for_one():
    css = (STATIC / "dashboard.css").read_text()
    narrow = [body for head, body in blocks(css, "@container cases") if "(max-width:" in head]
    assert narrow, "the pager has no rule for a narrow card"
    decls = [d for s, d in rules(narrow[0]) if s == ".cases-range"][0]
    assert "order: -1" in decls and "flex-basis: 100%" in decls


def test_the_pager_is_a_row_with_the_buttons_at_the_two_ends():
    css = (STATIC / "dashboard.css").read_text()
    row = [d for s, d in rules(css) if s == ".cases-pager"][0]
    assert "display: flex" in row and "justify-content: space-between" in row
    assert "flex-wrap: wrap" in row, "the pager cannot give way on a narrow card"
    assert "text-align: center" in [d for s, d in rules(css) if s == ".cases-range"][0]


def test_the_card_keeps_the_list_and_the_pager_together_at_the_top():
    """The pager is under the last row. When the row is taller than the card needs
    (the card beside it is), the extra room goes under the pager, not between
    the list and the pager."""
    css = (STATIC / "dashboard.css").read_text()
    card = [d for s, d in rules(css) if s == "volkit-cases"][0]
    assert "align-content: start" in card, "the list and the pager can spread apart"


def test_a_failed_read_is_not_asked_again_at_once(settings, monkeypatch):
    from django.core.cache import cache

    from dashboard import cases

    cache.clear()
    settings.VOLKIT_CASES_URL = "https://cases-down.example"
    calls = []

    def down():
        calls.append(1)
        raise OSError("down")

    monkeypatch.setattr(cases, "_fetch", down)
    assert cases.stale_cases() == [] and cases.stale_cases() == []
    assert len(calls) == 1
