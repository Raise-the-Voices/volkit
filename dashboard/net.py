"""URL facts: where this app is, as the browser sees it.

The origin is written down once here. It is the address every card of this app
talks to, and the address a write from another origin is compared against."""


def app_origin(request):
    """This app's own origin: its scheme and host, without a path."""
    return f"{request.scheme}://{request.get_host()}"
