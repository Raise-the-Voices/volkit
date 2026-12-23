"""The cards of a dashboard: what a dashboard file says, and what the page shows.

A dashboard is a file, dashboards/<name>.json: its cards in default order. A card is a
template in this dashboard app, or a custom element: this dashboard app's own, an app's,
or one from a library on an app's origin. A card of an app may name a second file of
that app by a relative "script" path. A card may also bring its own section: the
heading and the body it needs, when the card's shape is not the usual one. A card with
"requires" whose setting is unset, or of an app that is not under Apps, stays and says
it is not set up. A card marked "sidebar" sits in the
page's own column, beside the grid, and stays in view while the page scrolls. A card
that cannot be shown is left out and logged. How each person arranges it is theirs."""

import json
import logging
import re
from urllib.parse import unquote, urljoin, urlsplit

from django.conf import settings
from django.http import Http404
from django.templatetags.static import static

from .net import url_origin

TAG = re.compile(r"^[a-z][a-z0-9]*-[a-z0-9-]+$")
ATTR = re.compile(r"^data-[a-z0-9-]+$")
SHAPE = re.compile(r"^[a-z][a-z0-9-]*$")
log = logging.getLogger(__name__)
DASHBOARDS = settings.BASE_DIR / "dashboards"

# The levels a card's title can be: a heading (the default) or an eyebrow, the
# mock's small uppercase label. A level we do not know is a mistake in the card's
# file: it is logged, and the title stays a heading.
TITLE_LEVELS = ("", "eyebrow")

# The grid is twelve columns wide. A card that says where it sits says the
# column and the row; the two go together.
COLS = 12


def load_dashboard(name):
    """The dashboard file's cards."""
    path = DASHBOARDS / f"{name}.json"
    if not re.fullmatch(r"[a-z0-9-]+", name) or not path.is_file():
        raise Http404
    return json.loads(path.read_text())


def title_level(level, card_id):
    """The card's title level: a heading, or the mock's eyebrow."""
    if level in TITLE_LEVELS:
        return level
    log.warning("card %r: title_level %r is not a level", card_id, level)
    return ""


def position(c, card_id):
    """Where the card sits on the grid by default: the column and the row.

    A card that says nothing is packed into the row after the ones that do. A
    card that says half of it is a mistake in the file: it is logged, and the
    card is packed like the rest."""
    x, y = c.get("x"), c.get("y")
    if x is None and y is None:
        return {}
    if x is None or y is None:
        log.warning("card %r: x and y go together", card_id)
        return {}
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in (x, y)):
        log.warning("card %r: x and y are whole numbers", card_id)
        return {}
    if not 0 <= x < COLS or y < 0:
        log.warning("card %r: x is 0-%d and y is 0 or more", card_id, COLS - 1)
        return {}
    return {"x": x, "y": y}


def app_script(app, script, allowed):
    """The URL of a second component file of an app, or the reason it cannot be used.

    A card names it by a relative path ("embed/my-cases.js"), and it is resolved
    against the app's own address. An absolute URL, a host, a "..", a query or a
    fragment is not a path; and the result has to stay on the app's origin, which
    the page's script policy has to allow as well."""
    if not isinstance(script, str) or not script or script != script.strip():
        return None, "script is not a relative path"
    if "\\" in script or any(ord(ch) < 32 for ch in script):
        return None, f"script {script!r} is not a relative path"
    parts = urlsplit(script)
    if parts.scheme or parts.netloc or script.startswith("//") or "://" in script:
        return None, f"script {script!r} is not a relative path (no scheme or host)"
    if parts.query or parts.fragment or "?" in script or "#" in script:
        return None, f"script {script!r} has a query or fragment"
    if any(seg in ("..", ".") for seg in unquote(parts.path).split("/")):
        return None, f"script {script!r} goes up a directory"
    url = urljoin(app.app_url, script)
    if url_origin(url) != url_origin(app.app_url):
        return None, f"script {script!r} leaves the app's origin"
    if url_origin(url) not in allowed:
        return None, f"{url_origin(url)} has no component file under Apps, so its scripts are not allowed"
    return url, None


def build_card(c, apps, allowed):
    """One card from a dashboard file, or the reason it cannot be shown."""
    card = {"id": c.get("id"), "title": c.get("title", "")}
    if not card["id"]:
        return None, "no id"
    if c.get("in_section"):
        # A card that sits inside a section: it is not a card of the grid, so
        # it has no place on it. The section renders it.
        card["in_section"] = True
    elif c.get("sidebar"):
        # A card in the sidebar: the page's own column, beside the grid. Its
        # width is the page's, so it has no width out of twelve.
        card["sidebar"] = True
    else:
        card["w"] = int(c.get("w", 4))
    card["title_level"] = title_level(c.get("title_level", ""), card["id"])
    # The shape the card holds while it waits. The dashboard file names it, so
    # a card can be added, removed or moved without the shapes changing. A
    # name that is not a name is a mistake in the file: it is logged, and the
    # card holds the shape it would hold anyway.
    shape = c.get("skeleton")
    if shape:
        if not isinstance(shape, str) or not SHAPE.match(shape):
            log.warning("card %r: skeleton %r is not a name", card["id"], shape)
        else:
            card["skeleton"] = shape
    if "section" in c:
        # The card brings its own section: its own heading, its own body.
        card["section"] = c["section"]
        return card, None
    if "template" in c:
        card["template"] = c["template"]
        return card, None
    if not TAG.match(c.get("tag", "")):
        return None, f"tag {c.get('tag')!r} is not a custom element name"
    attrs = c.get("attrs", {})
    if not all(ATTR.match(k) and isinstance(v, str) for k, v in attrs.items()):
        return None, "attrs must be data-* names with string values"
    card.update(tag=c["tag"], attrs=attrs)
    if "app" in c:
        app = apps.get(c["app"])
        if app is None:
            return None, f"no app {c['app']!r} (add it under Apps in the admin)"
        if "script" in c:
            # An app's second component file, by a relative path on the app.
            script, problem = app_script(app, c["script"], allowed)
            if problem:
                return None, problem
            card.update(app=app, script=script)
        else:
            card.update(app=app, script=app.embed_url or None)
    elif "script" in c:
        if "://" in c["script"]:
            if url_origin(c["script"]) not in allowed:
                return None, f"{url_origin(c['script'])} is not an app's origin (add it under Apps)"
            card["script"] = c["script"]
        else:
            card.update(own=True, script=static(c["script"]))
    else:
        return None, "needs template, app, or script"
    return card, None


def setting_is_on(card, dashboard):
    """Whether the card's "requires" setting is set.

    A name that is not a setting is a mistake, and it is logged. A setting that
    is unset means the card is off, and that is not worth a warning."""
    name = card.get("requires")
    if not name:
        return True
    if not hasattr(settings, name):
        log.warning("dashboard %s: card %r wants the setting %r, which does not exist",
                    dashboard, card.get("id"), name)
        return False
    return bool(getattr(settings, name))


def off(c):
    """The card as it shows while it is not set up: the same place on the page,
    its title and one line. No script and no component."""
    kept = {key: c[key] for key in ("id", "title", "w", "x", "y", "band", "band_title",
                                    "band_sub", "sidebar") if key in c}
    return {**kept, "section": "dashboard/off_card.html"}


def cards_for(spec, dashboard, apps, allowed):
    """The cards the page shows, and the scripts they need.

    Three places a card can sit:

      side  the page's own column, beside the grid
      grid  the grid, where the person arranges it
      in    inside a section, where the section's own heading is

    A card that sits in a section is not a card of the grid: it has no place
    on it, and the person cannot drag it about. It is still built the same
    way — the app's own backend and page go on the element, and the app's
    component file is loaded — but the section renders it.

    The grid's cards are grouped into bands. A band is a group of cards under
    one heading, and the mock's rail runs down the column of bands. The
    heading is a card of the grid too — one that spans the whole width and
    cannot be moved — so the grid packs it as a row of its own and the band's
    own cards come under it. A card that names no band keeps its own
    heading, the way it always had.

    Returns the sidebar cards, the grid cards, the in-section cards by their
    id, and the scripts, in the file's order."""
    side, grid, inside, scripts = [], [], {}, []
    bands = set()
    for c in spec.get("cards", []):
        if not setting_is_on(c, dashboard):
            # The setting is unset: the card stays and says it is not set up.
            # A part inside a section, or a setting that does not exist, is left out.
            if c.get("in_section") or not hasattr(settings, c["requires"]):
                continue
            c = off(c)
        elif c.get("app") and c["app"] not in apps and not c.get("in_section"):
            log.warning("dashboard %s: card %r is off: no app %r (add it under Apps in the admin)",
                        dashboard, c.get("id"), c["app"])
            c = off(c)
        card, problem = build_card(c, apps, allowed)
        if problem:
            # A card with a mistake in it keeps its place too, when it has a name
            # to show. A part inside a section, or a nameless entry, is left out.
            keeps = c.get("id") and c.get("title") and not c.get("in_section")
            log.warning("dashboard %s: card %r %s: %s", dashboard, c.get("id"),
                        "is off" if keeps else "left out", problem)
            if not keeps:
                continue
            card, _ = build_card(off(c), apps, allowed)
        if card.get("script") and card["script"] not in scripts:
            scripts.append(card["script"])
        # The level of the card's heading: the page's name is the first, a band's the
        # second, so a card of a band is the third and a card on its own the second.
        card["level"] = 3 if c.get("band") else 2
        if card.get("in_section"):
            inside[card["id"]] = card
        elif card.get("sidebar"):
            side.append(card)
        else:
            heading = band_heading(card, c, bands)
            if heading is not None:
                heading["band_first"] = not bands
                bands.add(c.get("band"))
                # The card that heads the band does not say the band's name
                # again: the name is on the rail, above it. The card is
                # labelled by the rail's heading.
                card["band_first"] = True
                card["band_title_id"] = f"{heading['id']}-title"
                # A card that says the band's name in its own heading row says
                # so in the dashboard file. The band then leaves the name out
                # of its own row, and the card carries it — with the editor's
                # button beside it, inside the card's own width.
                if c.get("band_title_in_card"):
                    heading["band_title_in_card"] = True
                    card["band_title_in_card"] = True
                    card["band_title"] = heading["band_title"]
                    card["band_sub"] = heading["band_sub"]
                grid.append(heading)
            grid.append(card)
    return side, grid, inside, scripts


def band_heading(card, spec_card, bands):
    """The band a grid card belongs to, and the heading of that band.

    A card names its band with "band". The band is named by its first card,
    and it carries the heading the mock puts on the rail: the title, and the
    line under it. A card that names no band has no band heading: the heading
    of such a card comes from the card itself."""
    name = spec_card.get("band")
    if not name:
        return None
    if name in bands:
        return None
    return {
        "id": f"band-{name}",
        "band": True,
        "band_title": spec_card.get("band_title", ""),
        "band_sub": spec_card.get("band_sub", ""),
        "w": COLS,
    }
