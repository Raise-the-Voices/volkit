"""The nav bar's second row: the places a volunteer goes to.

One tool is one place and where it is. The places come from the settings and
from the guide the onboarding list names. A place that is not set is left out,
the way a card with nothing to show is left out: an unset setting means off,
never an error.

The row carries no counts. The task board and the cases app own their counts,
and neither has published one for this bar, so none is written here."""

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
    # The one to ask: they are in the team chat, so their tool goes there too.
    add(row, settings.VOLKIT_HELP_NAME, settings.VOLKIT_TEAM_CHAT_URL)
    return row


def add(row, label, url):
    """One tool: a name and a place. A tool with no place is left out."""
    label = (label or "").strip()
    url = place_url(url)
    if not label or not url:
        return
    row.append({"label": label, "url": url})


def row(places):
    """The second row: the tools, and the places the row does not show already.

    A place whose address the row already carries is not said twice: the row
    holds one link to each place, whether or not the address carries a slash."""
    row = tools()
    shown = {t["url"].rstrip("/") for t in row}
    for p in places:
        label = (p.get("label") or "").strip()
        url = place_url(p.get("url"))
        if not label or not url or url.rstrip("/") in shown:
            continue
        row.append({"label": label, "url": url})
        shown.add(url.rstrip("/"))
    return row
