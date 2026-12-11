"""The nav bar's row of places: the tools a volunteer goes to.

One tool is one place and where it is. The places come from the settings and
from the guide the onboarding list names. A place that is not set is left out,
the way a card with nothing to show is left out: an unset setting means off,
never an error.

Each place carries a kind: what sort of place it is. The kind is how the bar knows
what to say about the place — how many of the board's tasks are open, how many
cases need attention — and it is what tells one place from another when a
deployment points two of them at one address.

One address is one link. The settings give the default places, and the places
an admin has written down say the same ones again, so each address is kept
once: a place an admin has written down wins over the setting that names the
same address, because the admin's own words are the ones shown.

Two places that are not the same place are not merged, even when a deployment
points them at one address: the guide and the team chat are two places, and
one of them silently vanishing would be worse than one address being a link
twice.

A place is named by whoever named it last: the settings say "Task board" and
an admin says "Tasks", and both are the task board. So each place answers to
every name it goes by, and the names are here, in one place, next to the
setting that gives the address."""

from django.conf import settings

from .models import NavPlace
from .onboarding import onboarding_list


def place_url(url):
    """A place's address, as a link: the root of a site gets its slash."""
    url = (url or "").strip()
    if not url:
        return ""
    _, _, rest = url.partition("://")
    if rest and "/" not in rest:
        return f"{url}/"
    return url


def guide_url():
    """The onboarding guide: the list's own guide, the one place it is written."""
    _, guide = onboarding_list()
    return guide


def tools():
    """The tools of the row: the places that are set, in the order they are read."""
    row = []
    for label, _names, kind, setting in PLACES:
        url = place_address(kind, setting)
        add(row, label, url, kind)
    # The person to ask is a place too: they are where a volunteer goes when
    # they are stuck. They are spoken in the team chat, so that is where the
    # link goes.
    name = settings.VOLKIT_HELP_NAME.strip()
    if name:
        add(row, name, settings.VOLKIT_TEAM_CHAT_URL, "person")
    return row


def admin_places():
    """The places an admin has written down, as {address: (label, kind)}.

    A place an admin has written down for one of the settings' places is the
    same place said in the admin's own words: it takes the kind of the place
    whose address it names, so the bar still knows what it is, and it is shown
    under the words the admin chose.

    A place whose address is not one the settings name keeps its own kind, for
    the places that are not one of the settings' places at all.
    """
    known = {}
    for _label, _names, kind, setting in PLACES:
        url = place_url(place_address(kind, setting))
        if url:
            known[url] = kind
    out = {}
    for place in NavPlace.objects.all():
        url = place_url(place.url)
        if not url:
            continue
        out[url] = (place.label, known.get(url, ""))
    return out


# The places of the row, in the order they are read. Each one names the setting
# that gives its address, the kind it is — which is what the bar says about it
# — and every name it goes by: the settings say "Task board" and an admin says
# "Tasks", and both are the task board.
PLACES = (
    ("Task board", ("Task board", "Tasks"), "board", "VOLKIT_TASK_BOARD_URL"),
    ("Cases", ("Cases",), "cases", "VOLKIT_CASES_URL"),
    ("Onboarding guide", ("Onboarding guide", "Handbook"), "guide", None),
    ("Team chat", ("Team chat",), "chat", "VOLKIT_TEAM_CHAT_URL"),
)

# The setting that names the page a volunteer goes to, where the app's own
# address is not that page.
WEB_PAGES = {
    "board": "VOLKIT_TASK_BOARD_WEB_URL",
    "cases": "VOLKIT_CASES_PAGE",
}


def place_address(kind, setting):
    """The address of a place, for a person to go to.

    The settings give the addresses of the apps this app reads. An app's
    address is where its API lives, and an API is not always a page a person
    can read, so an app may name the page a volunteer goes to on its own.
    Without that, the app's own address is the best there is.

    The guide is not a setting at all: the onboarding list names it."""
    if setting is None:
        return guide_url()
    web = WEB_PAGES.get(kind)
    if web:
        page = getattr(settings, web, "").strip()
        if page:
            return page
    return getattr(settings, setting, "")


def place_of(name):
    """The address of the place a name goes by, and the name the row shows it
    under. A name that is not a place's is left out: the row has no address to
    give it, and the place it names is not the one that was asked for."""
    name = (name or "").strip()
    if not name:
        return None
    for label, names, kind, setting in PLACES:
        if name not in names:
            continue
        url = place_url(place_address(kind, setting))
        if not url:
            return None
        return {"label": label, "url": url, "kind": kind}
    return None


def add(row, label, url, kind=""):
    """One tool: a name, a place, and the kind of place it is. A tool with no
    place is left out."""
    label = (label or "").strip()
    url = place_url(url)
    if not label or not url:
        return
    tool = {"label": label, "url": url}
    if kind:
        tool["kind"] = kind
    row.append(tool)


def row():
    """The row of places the bar shows: the places the settings name, and the
    places an admin has written down for them.

    The bar carries the places a volunteer goes to and nothing else. Each place
    is named by whoever named it last: the settings say "Task board" and an
    admin says "Tasks", and both are the task board. So a place an admin has
    written down for one of the settings' places is shown under the admin's own
    words, and it takes the kind of the place whose address it names, so the
    bar still knows what it is and what to say beside it.

    One address is one link: a place whose address the bar already shows, for
    the same kind of place, is not shown again.

    Two places that are not the same place keep their own rows even when a
    deployment points them at one address: the guide and the team chat are two
    places, and one of them silently vanishing would be worse than one address
    being a link twice."""
    said = admin_places()
    out = []
    for tool in tools():
        url = tool["url"]
        label, kind = said.get(url, (tool["label"], tool.get("kind", "")))
        add(out, label, url, kind)
    return out
