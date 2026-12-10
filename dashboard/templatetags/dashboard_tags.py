from django import template
from django.utils.html import format_html, format_html_join

register = template.Library()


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
