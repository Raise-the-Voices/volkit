"""The text of a stylesheet or a component that is kept in parts, for the tests that read it."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
STYLES = ROOT / "dashboard" / "templates" / "dashboard" / "_styles.html"


def next_js():
    """The "Do this next" card: next.js, and the modules it opens the door to."""
    parts = [path for path in sorted((STATIC / "next").glob("*.mjs")) if path.name != "schema.mjs"]
    return "\n".join(path.read_text() for path in [STATIC / "next.js", *parts])


def page_css_files():
    """The page's own stylesheets, in the order the page links them: the order the cascade reads."""
    return [STATIC / name for name in re.findall(r"\{% static '(css/[\w-]+\.css)' %\}", STYLES.read_text())]


def page_css():
    return "".join(path.read_text() for path in page_css_files())
