"""The page's footer: what the page is, and the places it goes to.

The places are the nav places: the rows an admin writes down under Nav places,
each a label and an address. The address may be absolute, or a path on this
app. A place with no address is left out, the way the nav bar leaves one out:
an unset place means off, never an error.

Beside them are the site's own pages, "About & contact" and "Privacy", each from
its own setting. They are the footer's alone: the nav bar does not carry them.
So are "Your data" and "Had a problem? Tell us", which only a signed-in person gets."""

from urllib.parse import urlsplit

from django.conf import settings
from django.urls import reverse

from .models import NavPlace
from .navtools import place_url
from .onboarding import web_url


def about_links():
    """The site's own pages, each with an https address. One with none is left out."""
    named = (("About & contact", settings.VOLKIT_ABOUT_URL), ("Privacy", settings.VOLKIT_PRIVACY_URL))
    return [{"label": label, "url": web_url(url)} for label, url in named if web_url(url)]


def feedback_url(request):
    """Where a signed-in person says what went wrong, or "" for no link.

    The address is the setting's and carries nothing about the person or the page."""
    user = getattr(request, "user", None)
    return web_url(settings.VOLKIT_FEEDBACK_URL) if user and user.is_authenticated else ""


def data_url(request):
    """The address of "Your data" for a signed-in person, or "" for no link.

    Built the way the places are: on this app's own host, so it is right on whatever host
    the page is answered on (a shared post may be read from another)."""
    user = getattr(request, "user", None)
    return request.build_absolute_uri(reverse("my-data")) if user and user.is_authenticated else ""


def places(request):
    """The footer's places: the nav places, each with an address a browser follows.

    An address that is already absolute is left as it is. A path on this app
    becomes an address on this app's own host, so the link is right on
    whatever host the page is answered on."""
    out = []
    for p in NavPlace.objects.all():
        label = (p.label or "").strip()
        url = place_url(p.url)
        if not label or not url:
            continue
        if not urlsplit(url).scheme:
            url = request.build_absolute_uri(url if url.startswith("/") else "/" + url)
        out.append({"label": label, "url": url})
    return out
