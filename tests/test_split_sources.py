"""The files kept in parts: every part is used, and none is loaded that is not there."""

import re

from sources import ROOT, STATIC, page_css_files


def test_every_stylesheet_of_the_page_is_linked_once():
    linked = page_css_files()
    assert len(linked) == len(set(linked))
    assert set(linked) == set((STATIC / "css").glob("*.css"))


def test_the_failed_page_links_stylesheets_that_exist():
    """500.html writes its addresses as they are, so no build step would miss a wrong one."""
    page = (ROOT / "dashboard" / "templates" / "500.html").read_text()
    names = re.findall(r'href="/static/([\w/-]+\.css)"', page)
    assert "css/base.css" in names
    for name in names:
        assert (STATIC / name).is_file(), name
