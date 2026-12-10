"""The nav bar's row of places: the tools a volunteer goes to.

One tool is one place and where it is. The places come from the settings and
from the guide the onboarding list names. A place that is not set is left out,
the way a card with nothing to show is left out: an unset setting means off,
never an error.

The row carries no counts. The task board and the cases app own their counts,
and neither has published one for this bar, so none is written here.

One address is one link. The settings give the default places, and the places
an admin has written down say the same ones again, so each address is kept
once: a place an admin has written down wins over the setting that names the
same address, because the admin's own words are the ones shown."""

from django.conf import settings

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
    add(row, "Task board", settings.VOLKIT_TASK_BOARD_URL)
    add(row, "Cases", settings.VOLKIT_CASES_URL)
    add(row, "Onboarding guide", guide_url())
    add(row, "Team chat", settings.VOLKIT_TEAM_CHAT_URL)
    return row


def add(row, label, url):
    """One tool: a name and a place. A tool with no place is left out."""
    label = (label or "").strip()
    url = place_url(url)
    if not label or not url:
        return
    row.append({"label": label, "url": url})


def row(places):
    """The row of places: the tools, then the places an admin has written down.

    An address is one link, however many times it is named. The tools come
    first and the admin's own places after them, and every address is kept
    once: where an address is named more than once, the name an admin has
    written down is the one shown, and the place the address had in the row is
    the place it keeps. The admin's words are the ones shown, the row still
    reads in the order it did, and no address is a link twice."""
    named = []
    for tool in tools():
        named.append([tool["label"], tool["url"]])
    for p in places:
        label = (p.get("label") or "").strip()
        url = place_url(p.get("url"))
        if not label or not url:
            continue
        named.append([label, url])

    row = []
    for label, url in named:
        for t in row:
            if t["url"].rstrip("/") == url.rstrip("/"):
                # The name an admin gave wins; the place in the row is kept.
                t["label"] = label
                break
        else:
            row.append({"label": label, "url": url})
    return row
