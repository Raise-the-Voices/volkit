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
    """The light block's tokens, as {name: value}."""
    css = THEME.read_text()
    block = re.search(r":root\s*\{(.*?)\}", css, re.S)
    assert block, "theme.css has no :root block"
    return {
        name: value.strip()
        for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", block.group(1))
    }


def tight(value):
    """A value with the whitespace taken out, so two spellings of one value match."""
    return re.sub(r"\s+", "", value)


def styled_files():
    """The files a person sees styled by: the static files but the theme itself,
    and the templates. The vendored files are somebody else's."""
    for path in sorted(STATIC.rglob("*")):
        if not path.is_file():
            continue
        if path == THEME or "vendor" in path.parts:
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
    theme is the one place; everything else names its variables."""
    for path in styled_files():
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


def test_no_font_size_is_written_outside_the_theme():
    """A size written in a stylesheet is a second place to change it. The theme
    holds the scale; every rule names a step of it."""
    for path in styled_files():
        left = without_var_calls(path.read_text())
        for decl in FONT.findall(left):
            assert "px" not in decl, f"{path.name} writes a font size: {decl.strip()!r}"


def without_media(css):
    """The stylesheet without its media queries: a size inside one cannot be a
    variable, because a media query takes no var()."""
    out = []
    i = 0
    while True:
        start = css.find("@media", i)
        if start == -1:
            out.append(css[i:])
            break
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


def test_a_task_s_title_is_its_own_card_s_heading():
    """A task is a card of its own, so its title is that card's heading: the
    same size as any other card's heading, and under the section's heading
    above it."""
    tokens = theme_tokens()

    def size(name):
        return float(tokens[name].replace("px", ""))

    assert size("--theme-size-task-title") <= size("--theme-size-section")
    assert size("--theme-size-task-title") == size("--theme-size-card-title")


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

