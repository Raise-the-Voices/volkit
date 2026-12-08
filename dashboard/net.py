"""URL facts: where this app is, as the browser sees it, and where a URL points.

The origin is written down once here. It is the address every card of this app
talks to, the address a write from another origin is compared against, and the
shape a script's URL is reduced to before it is checked against the apps."""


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
