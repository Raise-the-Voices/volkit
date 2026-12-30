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


def test_the_card_s_door_names_every_part_and_every_import_is_there():
    parts = {path.name for path in (STATIC / "next").glob("*.mjs")}
    door = (STATIC / "next.js").read_text()
    assert set(re.findall(r"^//   ([\w-]+\.mjs)", door, re.M)) == parts
    for name in parts:
        for needed in re.findall(r"from '\./([\w-]+\.mjs)'", (STATIC / "next" / name).read_text()):
            assert needed in parts, f"{name} imports {needed}"


def imported_by(door):
    """The door and every module it reaches by a static import: what the browser has to have before it runs."""
    found, waiting = [], [door]
    while waiting:
        path = waiting.pop()
        if path not in found:
            found.append(path)
            waiting += [(path.parent / name).resolve()
                        for name in re.findall(r"^import [^;]*?'(\.{1,2}/[^']+)';", path.read_text(), re.M)]
    return {str(path.relative_to(STATIC)) for path in found}


def test_the_page_names_every_module_its_scripts_wait_for(client, started):
    """A module the page does not name is found only when the one that imports it has come,
    and each step costs a phone one more round trip before the tasks show."""
    client.force_login(started)
    body = client.get("/").content.decode()
    named = re.findall(r'<link rel="modulepreload" href="/static/([^"]+)">', body)
    assert len(named) == len(set(named))
    assert set(named) == imported_by(STATIC / "embed/grid/element.js") | imported_by(STATIC / "next/element.mjs")
