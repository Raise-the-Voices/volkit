"""URL facts: where this app is, as the browser sees it, and where a URL points.

The origin is written down once here. It is the address every card of this app
talks to, the address a write from another origin is compared against, and the
shape a script's URL is reduced to before it is checked against the apps.

`open_secret` is how a request that carries a secret is sent to another system, and
`whole_answer` goes around a read of one, so an answer that breaks off is a failed read."""

import http.client
import urllib.error
import urllib.request
from contextlib import contextmanager
from urllib.parse import urlsplit

DEFAULT_PORTS = {"http": 80, "https": 443}


def _place(url):
    """The scheme, host and port of a URL, with the port its scheme stands for."""
    parts = urlsplit(url)
    return parts.scheme, parts.hostname, parts.port or DEFAULT_PORTS.get(parts.scheme)


class _SamePlaceRedirect(urllib.request.HTTPRedirectHandler):
    """Follows an answer that moves only where the secret already goes: the same
    address, or the same host over https in place of http. urllib sends every
    header on, so any other move would hand the secret to another host; it is an
    error instead, with the answer's own 3xx code."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        here, there = _place(req.full_url), _place(newurl)
        secured = here[0] == "http" and here[2] == 80 and there == ("https", here[1], 443)
        if there != here and not secured:
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_secret_opener = urllib.request.build_opener(_SamePlaceRedirect)


def open_secret(request, timeout):
    """`urlopen` for a request that carries a secret."""
    return _secret_opener.open(request, timeout=timeout)


class BrokenAnswer(ValueError):
    """Another system began to answer and broke off. A ValueError, which its readers
    already take for an answer that cannot be read."""


@contextmanager
def whole_answer():
    """Around one read of another system. http.client's own errors (an answer cut short,
    a broken status line) are neither OSError nor ValueError, so without this they pass
    every reader's `except` and the page fails instead of the card."""
    try:
        yield
    except http.client.HTTPException as error:
        raise BrokenAnswer(f"the answer broke off ({type(error).__name__})") from error


def no_answer(error):
    """Whether a failed read got no answer at all: nothing there, or the time ran out.

    That is the other system's trouble, and the next person would only wait for it again.
    An answer that refuses may be about the one thing that was asked."""
    return isinstance(error, OSError) and not isinstance(error, urllib.error.HTTPError)


def app_origin(request):
    """This app's own origin: its scheme and host, without a path."""
    return f"{request.scheme}://{request.get_host()}"


def login_url(request):
    """Where a person signs in, on this app's own address.

    The path is written down once, here. The nav bar and the cards that offer a
    way back in both ask this."""
    return request.build_absolute_uri("/auth/login/")


def url_origin(url):
    """The origin of a URL: its scheme and host, without a path."""
    scheme, _, rest = url.partition("://")
    return f"{scheme}://{rest.split('/', 1)[0]}"


def url_host(url):
    """The host of a URL: what a person reads in a link."""
    _, _, rest = url.partition("://")
    return rest.split("/", 1)[0]
