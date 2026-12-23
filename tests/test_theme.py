"""The theme: the one place a colour is written down.

The look and feel lives in embed/theme.css as --theme-* variables. Everything
else names those variables. A published component (nav.js, grid/grid.css) may
run on a page that loads no theme.css, so it carries the theme's values as
var() fallbacks; those fallbacks are checked against the theme, so a change to
the theme does not leave the fallback behind.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
TEMPLATES = ROOT / "dashboard" / "templates"
THEME = STATIC / "embed" / "theme.css"

# The font stacks are shortened on purpose in a fallback: a page without the
# theme gets the system's own font, not PT Sans.
FONT_TOKENS = {"--theme-font-body", "--theme-font-head", "--theme-font-mono"}

HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
RGB = re.compile(r"\b(?:rgba?|hsla?)\s*\(")
FONT = re.compile(r"\bfont(?:-size)?\s*:[^;}]*")


def var_calls(text):
    """Every var() in a text, as (name, fallback), with nested parentheses kept whole."""
    calls = []
    end_of_last = 0
    for match in re.finditer(r"\bvar\(", text):
        if match.start() < end_of_last:
            continue
        depth = 0
        close = None
        for i in range(match.end() - 1, len(text)):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    close = i
                    break
        if close is None:
            continue
        end_of_last = close
        body = text[match.end():close]
        if body.startswith("--gs-"):
            continue  # GridStack's own facts, which it writes on the grid: not a token of the theme
        depth = 0
        for i, char in enumerate(body):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char == "," and depth == 0:
                calls.append((body[:i].strip(), body[i + 1:].strip()))
                break
        else:
            calls.append((body.strip(), None))
    return calls


def without_var_calls(text):
    """The text with every var() call taken out, so what is left is what is written."""
    out = []
    last = 0
    for match in re.finditer(r"\bvar\(", text):
        out.append(text[last:match.start()])
        depth = 0
        for i in range(match.end() - 1, len(text)):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
                if depth == 0:
                    last = i + 1
                    break
        else:
            last = match.start()
    out.append(text[last:])
    return "".join(out)


def theme_tokens():
    """The light block's tokens, as {name: value}.

    The dark half of the palette lives in the same block, under the
    --theme-dark-* names. Those are the dark values, not the light ones, so
    they are not part of the light theme: a rule that names --theme-dark-bg
    is a rule that reads the dark half, and there is no light value for it.
    """
    css = THEME.read_text()
    block = re.search(r":root\s*\{(.*?)\}", css, re.S)
    assert block, "theme.css has no :root block"
    return {
        name: value.strip()
        for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", block.group(1))
        if not name.startswith("--theme-dark-")
    }


def dark_tokens():
    """The dark block's tokens, as {name: value}.

    The dark block is the dark half of the palette: the --theme-dark-* names
    in the :root block. A token that is only in the light block keeps its
    light value on a dark page: a pale word on a dark card, or a dark card
    that is not there.
    """
    css = THEME.read_text()
    block = re.search(r":root\s*\{(.*?)\}", css, re.S)
    assert block, "theme.css has no :root block"
    return {
        "--theme-" + name[len("--theme-dark-"):]: value.strip()
        for name, value in re.findall(r"(--theme-dark-[\w-]+)\s*:\s*([^;]+);", block.group(1))
    }


def is_colour(value):
    """Whether a value is a colour, and so has to be read for the dark."""
    return bool(re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", value))


def tight(value):
    """A value with the whitespace taken out, so two spellings of one value match."""
    return re.sub(r"\s+", "", value)


def styled_files():
    """The files a person sees styled by: the static files but the theme itself,
    and the templates. The vendored files are somebody else's."""
    for path in sorted(STATIC.rglob("*")):
        if not path.is_file():
            continue
        if path == THEME or "vendor" in path.parts or path.suffix == ".woff2":
            continue
        yield path
    for path in sorted(TEMPLATES.rglob("*")):
        if path.is_file():
            yield path


def test_every_fallback_is_the_theme_s_value():
    """A published component carries the theme's values for a page with no
    theme.css. A fallback that is not the theme's value is a second, stale copy
    of the look."""
    tokens = theme_tokens()
    checked = 0
    for path in styled_files():
        text = path.read_text()
        for name, fallback in var_calls(text):
            if fallback is None or name in FONT_TOKENS:
                continue
            assert name in tokens, f"{path.name} names {name}, which the theme does not have"
            assert tight(fallback) == tight(tokens[name]), (
                f"{path.name}: {name} falls back to {fallback!r}, "
                f"the theme has {tokens[name]!r}"
            )
            checked += 1
    assert checked, "no fallback is checked"


def test_no_colour_is_written_outside_the_theme():
    """A colour written in a stylesheet is a second place to change it. The
    theme is the one place; everything else names its variables. The icon is the
    one exception: an SVG file cannot read them, and tests/test_page_head.py holds
    its copies to the theme."""
    for path in styled_files():
        if path.name == "favicon.svg":
            continue
        left = without_var_calls(path.read_text())
        hexes = HEX.findall(left)
        assert not hexes, f"{path.name} writes the colour {hexes[0]} instead of naming a token"
        rgbs = RGB.findall(left)
        assert not rgbs, f"{path.name} writes an rgb colour instead of naming a token"


def test_the_theme_has_a_value_for_every_token_it_uses():
    """A token that the theme does not have falls back to nothing: the rule
    that names it has no colour."""
    tokens = theme_tokens()
    for path in styled_files():
        for name, _ in var_calls(path.read_text()):
            assert name in tokens, f"{path.name} names {name}, which the theme does not have"


def test_every_colour_is_read_for_the_dark():
    """A colour that the dark block does not have keeps its light value on a
    dark page: a pale word on a dark card, a light chip on a dark card, a dark
    card that is not there. Every colour in the light block is read again for
    the dark."""
    light = theme_tokens()
    dark = dark_tokens()
    for name, value in light.items():
        if not is_colour(value):
            continue
        assert name in dark, f"{name} is {value!r}, and the dark page has no value for it"


def test_the_dark_block_reads_no_colour_the_light_block_does_not_have():
    """A value for the dark that names a token the light does not have is a
    colour nothing uses: a second place to change it."""
    light = theme_tokens()
    dark = dark_tokens()
    for name in dark:
        assert name in light, f"the dark block has {name}, which the light block does not have"


def test_no_font_size_is_written_outside_the_theme():
    """A size written in a stylesheet is a second place to change it. The theme
    holds the scale; every rule names a step of it."""
    for path in styled_files():
        left = without_var_calls(path.read_text())
        for decl in FONT.findall(left):
            assert "px" not in decl, f"{path.name} writes a font size: {decl.strip()!r}"


# The sizes a rule may write out, and why each one is not a room:
#   0px   the origin of a background position: the same place as 0 and as 0%
#          (embed/volkit.css, the plant's line of ground)
#   1em   a height that follows the text beside it (dashboard.css, a status row)
# A media or a container query takes no var(), so a breakpoint is not a size either.
ALLOWED_WRITTEN_SIZES = {"0px", "1em"}


def test_no_size_is_written_outside_the_theme():
    """A room written in a stylesheet is a second place to change it. The theme
    holds the scale; every rule names a step of it. The two exceptions are the
    ones that are not rooms: the origin of a background position, and a height
    that follows the text beside it."""
    for path in styled_files():
        left = without_media(without_var_calls(path.read_text()))
        for size in re.findall(r"\d*\.?\d+(?:px|rem|em)\b", left):
            assert size in ALLOWED_WRITTEN_SIZES, f"{path.name} writes a size: {size}"


def without_media(css):
    """The stylesheet without its media queries and its container queries: a size
    inside one cannot be a variable, because neither kind of query takes a
    var()."""
    out = []
    i = 0
    while True:
        starts = [css.find(at, i) for at in ("@media", "@container")]
        starts = [at for at in starts if at != -1]
        if not starts:
            out.append(css[i:])
            break
        start = min(starts)
        out.append(css[i:start])
        depth, j = 1, css.find("{", start) + 1
        while j < len(css) and depth:
            if css[j] == "{":
                depth += 1
            elif css[j] == "}":
                depth -= 1
            j += 1
        i = j
    return "".join(out)


def test_the_page_s_stylesheet_names_every_size():
    """A size written in the stylesheet is a second place to change it. The
    theme holds the scale; every rule names a step of it."""
    css = without_media((STATIC / "dashboard.css").read_text())
    sizes = re.findall(r"\d*\.?\d+px", without_var_calls(css))
    assert not sizes, f"dashboard.css writes a size: {sizes[0]}"


def test_the_section_s_script_writes_no_size():
    """The same in the script: a size there is a size written out."""
    for name in ("next.js", "task.js"):
        js = (STATIC / name).read_text()
        sizes = re.findall(r"\d*\.?\d+(?:px|em|rem)\b", js)
        assert not sizes, f"{name} writes a size: {sizes[0]}"


def test_the_type_scale_is_a_ladder():
    """The steps go down: a rule names a step of the scale, and the scale has
    one size for each job."""
    sizes = [float(size) for size in
             re.findall(r"--theme-size-[\w-]+:\s*(\d*\.?\d+)px", THEME.read_text())]
    assert sizes, "the theme has no size"
    assert sizes == sorted(sizes, reverse=True), f"the scale is not a ladder: {sizes}"


def test_the_spacing_scale_is_a_ladder():
    """The steps go up: the same step means the same room wherever it is used,
    and a step that is not on the ladder is a room of its own. The theme lists
    the steps in ladder order, so the order they are read in is the order they
    are written in."""
    spaces = [float(space) for space in
              re.findall(r"--theme-space-\d+:\s*(\d*\.?\d+)px", THEME.read_text())]
    assert spaces, "the theme has no space"
    assert spaces == sorted(spaces), f"the spacing scale is not a ladder: {spaces}"


def test_a_task_s_title_is_not_bigger_than_the_card_it_is_in():
    """The card's heading is the biggest thing in the card: a task in the list
    is under it, not over it."""
    tokens = theme_tokens()

    def size(name):
        return float(tokens[name].replace("px", ""))

    assert size("--theme-size-task-title") <= size("--theme-size-section")
    assert size("--theme-size-task-title") <= size("--theme-size-card-title")


def test_the_form_s_title_is_bigger_than_a_field_s_label():
    """The form is its own surface: its title is above the labels in it."""
    tokens = theme_tokens()

    def size(name):
        return float(tokens[name].replace("px", ""))

    assert size("--theme-size-dialog-title") > size("--theme-size-control")


def test_the_motion_is_quick_and_calm():
    """A change on the page should be felt, not waited for. The movements are
    short, and the slowest of them is still under a quarter of a second."""
    tokens = theme_tokens()

    def millis(name):
        return float(tokens[name].replace("ms", ""))

    assert 100 <= millis("--theme-duration-quick") <= 250
    assert 100 <= millis("--theme-duration") <= 250
    assert millis("--theme-duration-quick") <= millis("--theme-duration")
    assert "--theme-ease" in tokens
    assert "--theme-skeleton-pulse" in tokens


def test_no_duration_is_written_outside_the_theme():
    """A time written in a stylesheet is a second place to change it. The theme
    holds the motion; every rule names a step of it."""
    for path in styled_files():
        left = without_var_calls(path.read_text())
        for decl in re.findall(r"(?:transition|animation)[^;}]*", left):
            for time in re.findall(r"\d*\.?\d+m?s\b", decl):
                assert time in ("0s", "0ms"), f"{path.name} writes a time: {time}"


def test_the_placeholder_s_bars_are_widths_in_percent():
    """A bar of grey stands in for a line of text, and its width is a share of
    the line it stands in for. A width in pixels would be a size written out."""
    for name in ("dashboard.css", "embed/volkit.css"):
        css = (STATIC / name).read_text()
        for decl in re.findall(r"\.vk?-?bar[^{}]*\{[^}]*width\s*:\s*([^;]+);", css):
            assert "%" in decl or "var(" in decl, f"{name} writes a bar width: {decl!r}"


DESIGN_SYSTEM = ROOT / "docs" / "design-system.md"


def test_a_tap_target_is_big_enough_for_a_finger():
    """A finger is about this wide. A mark smaller than this is pressed by
    accident or missed, and the onboarding list is nothing but marks to press."""
    tokens = theme_tokens()

    def size(name):
        return float(tokens[name].replace("px", ""))

    assert size("--theme-control-tap") >= 36
    # The target fits inside the row it belongs to, so it cannot tick the step
    # below it by accident.
    assert size("--theme-control-tap") <= size("--theme-height-step")


def test_the_design_system_names_every_token():
    """The doc is the design system in writing. A token the theme holds and the
    doc does not name is a token nobody can find."""
    if not DESIGN_SYSTEM.exists():
        return
    doc = DESIGN_SYSTEM.read_text()
    for name in theme_tokens():
        assert name in doc, f"the design system does not name {name}"


def test_the_design_system_holds_the_theme_s_values():
    """The doc says what the theme says. A value in the doc that the theme does
    not have is a second place to change it."""
    if not DESIGN_SYSTEM.exists():
        return
    doc = DESIGN_SYSTEM.read_text()
    tokens = theme_tokens()
    dark = dark_tokens()
    for row in re.findall(r"\|\s*`(--theme-[\w-]+)`\s*\|([^|]*)\|([^|]*)\|", doc):
        name, light_cell, dark_cell = row[0], row[1], row[2]
        if name not in tokens:
            continue
        for cell, source in ((light_cell, tokens), (dark_cell, dark)):
            value = cell.strip().strip("`").split("`")[0].strip()
            if not value or value.startswith("—") or "/" in value:
                continue
            if name not in source:
                continue
            assert tight(value) == tight(source[name]), (
                f"the design system says {name} is {value!r}, the theme has {source[name]!r}"
            )


def test_the_design_system_holds_no_token_the_theme_does_not_have():
    """The doc and the theme agree in both directions. A token the doc names
    and the theme does not have is a token nobody can find in the place that
    holds the values: a step of the ladder that no rule walks on."""
    if not DESIGN_SYSTEM.exists():
        return
    doc = DESIGN_SYSTEM.read_text()
    tokens = theme_tokens()
    # The dark half's names are tokens too: they are the values the dark page
    # is built from, and a doc that names one must find it in the theme.
    dark_names = {"--theme-dark-" + n[len("--theme-"):] for n in tokens}
    for name in set(re.findall(r"`(--theme-[\w-]+)`", doc)):
        assert name in tokens or name in dark_names, (
            f"the design system names {name}, which the theme does not have"
        )


def test_every_space_step_is_used_somewhere():
    """A step of the ladder that no rule names is a step nobody walks on. The
    theme holds what is used."""
    tokens = theme_tokens()
    used = set()
    for path in styled_files():
        used.update(name for name, _ in var_calls(path.read_text()))
    for name in tokens:
        if name.startswith("--theme-space-"):
            assert name in used, f"{name} is in the theme, and no rule names it"


def test_the_cards_of_a_list_are_the_same_room_apart_closed_or_open():
    """The first row kept back sits in a list of its own, so the rule between
    sibling cards never reaches it: it carries the same room itself. A link
    alone in a card's actions takes no margin of its own, so a board row's link
    sits where a task's first button does."""
    css = (STATIC / "dashboard.css").read_text()
    sibling = re.search(r"\.next-item \+ \.next-item\s*\{([^}]*)\}", css)
    first = re.search(r"\.next-list \.vk-list-rest \.next-item:first-child\s*\{([^}]*)\}", css)
    assert sibling and first, "a rule for the room between cards is missing"
    assert sibling.group(1).strip() == first.group(1).strip(), "the two rooms differ"
    assert "var(--theme-space-12)" in first.group(1)
    alone = re.search(r"\.next-actions > \.next-board-link:only-child\s*\{([^}]*)\}", css)
    assert alone and "margin-top: 0" in alone.group(1)


def rule_of(css, selector):
    """The declarations of the rule that starts with the selector."""
    match = re.search(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}", css)
    assert match, f"dashboard.css has no rule for {selector}"
    return match.group(1)


def test_a_short_page_keeps_its_footer_at_the_bottom_of_the_window():
    """The body is a column as tall as the window and the page's content takes the
    rest, so the footer follows the content on a long page and stands at the
    bottom on a short one. The content's own room is its to keep: the page
    stays full width in the column, or its auto margins would shrink it."""
    css = (STATIC / "dashboard.css").read_text()
    body = rule_of(css, "body")
    assert "display: flex" in body and "flex-direction: column" in body
    assert "min-height: 100vh" in body and "min-height: 100dvh" in body
    assert "flex: 1 0 auto" in rule_of(css, "main.page")
    assert "width: 100%" in rule_of(css, ".page")


def luminance(colour):
    """How light a hex colour is, the way a contrast is worked out."""
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_a_placeholder_can_be_seen_on_a_dark_card():
    """The bars were the card's own colour in the dark, so the page looked empty
    while it was coming."""
    dark = dark_tokens()
    bar, card = luminance(dark["--theme-skeleton"]), luminance(dark["--theme-surface"])
    assert (bar + 0.05) / (card + 0.05) >= 1.5
    for sheet in (STATIC / "dashboard.css", STATIC / "embed" / "volkit.css"):
        assert "background: var(--theme-skeleton" in sheet.read_text(), sheet.name
