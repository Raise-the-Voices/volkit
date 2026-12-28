import re
from urllib.parse import urlencode

from django import template
from django.utils.html import conditional_escape, format_html, format_html_join
from django.utils.safestring import mark_safe

register = template.Library()

# A web address in a run of text: http or https, up to the next space, bracket or quote.
ADDRESS = re.compile(r"""https?://[^\s<>"']+""", re.I)
# What ends a sentence and not an address: "see https://example.org/page." links the page.
AFTER = ".,;:!?)]}"


@register.filter
def linked(text):
    """Text with its web addresses made links, and nothing else made of it.

    The words stay text: every piece is escaped, so a tag written in them is shown and
    not run. Only an http or https address becomes a link; it opens in a tab of its own.
    The link's words are the address as it was written."""
    text = "" if text is None else str(text)
    pieces = []
    last = 0
    for found in ADDRESS.finditer(text):
        address = found.group(0).rstrip(AFTER)
        if not re.match(r"https?://[^/]", address, re.I):
            continue
        end = found.start() + len(address)
        pieces.append(conditional_escape(text[last:found.start()]))
        pieces.append(format_html(
            '<a href="{0}" target="_blank" rel="noopener noreferrer">{0}</a>', address))
        last = end
    pieces.append(conditional_escape(text[last:]))
    return mark_safe("".join(pieces))


@register.simple_tag(takes_context=True)
def element_card(context, card):
    """A custom element card. data-up is the app's API, or this dashboard app for its own
    cards; `attrs` from the dashboard file add to or override it. The tag and
    attribute names were checked against patterns in cards.py.

    A card that is not there — the app it needs was never added under Apps —
    draws nothing: the page is not broken by it."""
    if not card:
        return ""
    attrs = {}
    if card.get("app"):
        attrs.update({"data-up": card["app"].api_url, "data-app": card["app"].app_url})
    elif card.get("own"):
        attrs["data-up"] = context["app_origin"]
    attrs.update(card.get("attrs", {}))
    return format_html(
        "<{0}{1}></{0}>", card["tag"],
        format_html_join("", ' {}="{}"', sorted(attrs.items())),
    )


@register.simple_tag(takes_context=True)
def admin_glance(context):
    """What needs a person, for the top of the admin's home: the requests waiting, the tasks
    past their day, the events coming. A line shows only to someone who may open that table.
    Which places are connected is said to a superuser alone."""
    from django.conf import settings
    from django.utils import timezone

    from .. import certificates, linkedtrust
    from ..events import from_today
    from ..models import Event, Task

    user = context["request"].user
    lines = []
    if user.has_perm("dashboard.view_certificaterequest"):
        lines.append({"label": "Certificate requests waiting", "count": certificates.open_requests(),
                      "url": "/admin/dashboard/certificaterequest/?issued_at__isempty=1&rejected_at__isempty=1"})
    if user.has_perm("dashboard.view_task"):
        lines.append({"label": "Tasks past their day", "count": Task.objects.filter(
            active=True, due_on__lt=timezone.localdate()).count(),
            "url": "/admin/dashboard/task/?active__exact=1&deadline=past"})
    if user.has_perm("dashboard.view_event"):
        lines.append({"label": "Events coming up", "count": Event.objects.filter(
            active=True, starts_at__gte=from_today()).count(),
            "url": "/admin/dashboard/event/?" + urlencode(
                {"active__exact": 1, "starts_at__gte": from_today().isoformat()})})
    places = []
    if user.is_superuser:
        places = [
            {"label": "Ghost posts", "on": bool(settings.VOLKIT_GHOST_URL and settings.VOLKIT_GHOST_CONTENT_KEY)},
            {"label": "Ghost drafts", "on": bool(settings.VOLKIT_GHOST_URL and settings.VOLKIT_GHOST_ADMIN_KEY)},
            {"label": "Task board", "on": bool(settings.VOLKIT_TASK_BOARD_URL)},
            {"label": "Cases", "on": bool(settings.VOLKIT_CASES_URL)},
            {"label": "LinkedTrust publishing", "on": linkedtrust.on()},
        ]
    return {"lines": lines, "places": places}


@register.simple_tag(takes_context=True)
def staff_pages(context):
    """The staff pages the signed-in person is offered, each with whether it is this page.
    Empty for a volunteer, so the partial draws nothing."""
    from dashboard import staffpages
    request = context["request"]
    current = request.resolver_match.url_name if request.resolver_match else None
    return [{"label": p.label, "path": p.path(), "current": p.url_name == current}
            for p in staffpages.for_user(request.user)]
