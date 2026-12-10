"""The page's footer: what the page is, and the places it goes to.

The places are the nav places: the rows an admin writes down under Nav places,
each a label and an address. The address may be absolute, or a path on this
app. A place with no address is left out, the way the nav bar leaves one out:
an unset place means off, never an error."""

from urllib.parse import urlsplit

from .models import NavPlace
from .navtools import place_url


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
