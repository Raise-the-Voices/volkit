"""What every page of this app needs in its context: the app's own facts.

The name of the app, the address it answers on, and the addresses its own card
templates need. Each one is written down once here."""

from django.conf import settings

from .net import app_origin


def volkit(request):
    """The app's own facts."""
    return {
        "site_name": settings.SITE_NAME,
        "app_origin": app_origin(request),
        "volkit_cases_url": settings.VOLKIT_CASES_URL,
    }
