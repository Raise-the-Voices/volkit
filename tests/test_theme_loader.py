"""The page's theme: the loader that puts the page on the right one.

The loader is a file of its own, loaded in the head of the page before it is
drawn. A script written in the page would break the page's own rules, which
allow scripts from files only.
"""

import re
from pathlib import Path

from django.test import override_settings

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
THEME_JS = STATIC / "theme.js"
BASE = ROOT / "dashboard" / "templates" / "dashboard" / "base.html"


def base_text():
    return BASE.read_text()


def test_the_page_loads_the_theme_before_it_is_drawn():
    """The page must not paint the light page on the way to the dark one, so
    the loader is loaded in the head, and it is not delayed."""
    text = base_text()
    head = text[:text.index("</head>")]
    assert "{% static 'theme.js' %}" in head, "the loader is not in the head"
    # A deferred or async script runs after the page is drawn, which is the
    # flash the loader is there to stop.
    script = [line for line in head.splitlines() if "theme.js" in line][0]
    assert "defer" not in script, "the loader waits for the page to be drawn"
    assert "async" not in script, "the loader waits for the page to be drawn"


def test_the_loader_is_a_file_and_not_a_script_in_the_page():
    """The page's own rules allow scripts from files only. A script written in
    the page is refused by the browser, and the page comes up without its
    theme."""
    text = base_text()
    assert "<script>" not in text, "the page writes a script in itself"
    for block in re.findall(r"<script[^>]*>(.*?)</script>", text, re.S):
        assert not block.strip(), "the page writes a script in itself"


def test_the_loader_names_the_choice_it_keeps():
    """The choice is kept under this app's own name, so it cannot be confused
    with another app's."""
    js = THEME_JS.read_text()
    assert "'volkit-theme'" in js, "the choice is kept under another app's name"


def test_the_page_opens_on_the_light_page_before_any_choice():
    """The light page is the one a person gets before they have chosen."""
    js = THEME_JS.read_text()
    assert "var DEFAULT = LIGHT;" in js, "the page opens on some other page"
    assert "read() || DEFAULT" in js, "the choice of the person is not read"


def test_the_page_follows_the_system_when_the_loader_is_not_there():
    """Without the loader the page says nothing about its theme, so the rule
    that reads the reader's own system is the one that holds. The page still
    works; it only follows the system until the person chooses."""
    css = (STATIC / "embed" / "theme.css").read_text()
    assert ':root:not([data-theme="light"])' in css, \
        "the page does not follow the reader's own system"
    assert ':root[data-theme="dark"]' in css, "the page does not take the choice"


def test_the_admin_keeps_its_own_theme():
    """Django's admin has a theme of its own, under a name of its own. The
    two must not meet: the admin's pages do not load the loader."""
    text = base_text()
    assert "theme.js" in text, "the page does not load the loader"
    # The admin's own key is "theme", this app's is "volkit-theme".
    admin = ROOT / "dashboard" / "templates" / "admin"
    assert not admin.exists(), "the admin has templates of its own"
    with override_settings():
        assert "volkit-theme" not in THEME_JS.read_text().replace("'volkit-theme'", ""), \
            "the admin's key and this app's key are the same"


def test_the_loader_is_served():
    """The loader is a file the browser fetches. It has to be there."""
    assert THEME_JS.exists()
    assert "use strict" in THEME_JS.read_text()
