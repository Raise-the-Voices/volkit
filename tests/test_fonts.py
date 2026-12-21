"""The two typefaces are this app's own files: the page asks no other host for them."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
BASE = ROOT / "dashboard" / "templates" / "dashboard" / "base.html"
FONTS_CSS = STATIC / "fonts.css"


def test_the_page_asks_no_font_host():
    text = BASE.read_text()
    assert "googleapis" not in text
    assert "gstatic" not in text


def test_the_page_preloads_the_two_latin_files_and_links_fonts_css_before_the_theme():
    text = BASE.read_text()
    for name in ("inter-normal-latin.woff2", "newsreader-normal-latin.woff2"):
        tag = re.search(r"<link rel=\"preload\"[^>]*" + re.escape(name) + r"[^>]*>", text)
        assert tag, f"{name} is not preloaded"
        for part in ('as="font"', 'type="font/woff2"', "crossorigin"):
            assert part in tag.group(0), f"the preload of {name} lacks {part}"
    assert text.index("fonts.css") < text.index("embed/theme.css")


def test_every_file_fonts_css_names_exists():
    urls = re.findall(r"url\('([^']+)'\)", FONTS_CSS.read_text())
    assert len(urls) == 6
    for url in urls:
        assert (STATIC / url).is_file(), f"{url} is not in dashboard/static"


def test_no_font_is_drawn_late():
    text = FONTS_CSS.read_text()
    assert "font-display: swap" not in text
    assert text.count("font-display: block") == text.count("@font-face")
