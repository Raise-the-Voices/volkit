"""The cards of a dashboard: what a dashboard file says, and what the page shows.

A dashboard is a file, dashboards/<name>.json: its cards in default order. A card is a
template in this dashboard app, or a custom element: this dashboard app's own, an app's,
or one from a library on an app's origin. A card may also bring its own section: the
heading and the body it needs, when the card's shape is not the usual one. A card with
"requires" shows only while that setting is set. A card marked "sidebar" sits in the
page's own column, beside the grid, and stays in view while the page scrolls. A card may
say where it sits on the grid: the column and the row. A card that cannot be shown is
left out and logged. How each person arranges it is theirs."""

import json
import logging
import re

from django.conf import settings
from django.http import Http404
from django.templatetags.static import static

from .net import url_origin

TAG = re.compile(r"^[a-z][a-z0-9]*-[a-z0-9-]+$")
ATTR = re.compile(r"^data-[a-z0-9-]+$")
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
        place = position(c, card["id"])
        if place and place["x"] + card["w"] > COLS:
            log.warning("card %r: x %d and w %d do not fit in %d columns",
                        card["id"], place["x"], card["w"], COLS)
        else:
            card.update(place)
    card["title_level"] = title_level(c.get("title_level", ""), card["id"])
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

    Returns the sidebar cards, the grid cards, the in-section cards by their
    id, and the scripts, in the file's order."""
    side, grid, inside, scripts = [], [], {}, []
    for c in spec.get("cards", []):
        if not setting_is_on(c, dashboard):
            continue
        card, problem = build_card(c, apps, allowed)
        if problem:
            log.warning("dashboard %s: card %r left out: %s", dashboard, c.get("id"), problem)
            continue
        if card.get("script") and card["script"] not in scripts:
            scripts.append(card["script"])
        if card.get("in_section"):
            inside[card["id"]] = card
        elif card.get("sidebar"):
            side.append(card)
        else:
            grid.append(card)
    return side, grid, inside, scripts
