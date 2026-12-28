"""What every page of this app needs in its context: the app's own facts.

The name of the app, the address it answers on, the addresses its own card
templates need, and the places the footer links to. Each one is written down
once here."""

from django.conf import settings

from .footer import about_links, data_url, feedback_url, places as footer_places
from .net import app_origin


def volkit(request):
    """The app's own facts."""
    return {
        "site_name": settings.SITE_NAME,
        "app_origin": app_origin(request),
        "volkit_cases_url": settings.VOLKIT_CASES_URL,
        # The page's footer: the places a volunteer goes to, on every page.
        "footer_places": footer_places(request),
        # The site's own pages in the footer: about and privacy, where they are set.
        "footer_about": about_links(),
        # Where a signed-in person says what went wrong, where it is set.
        "footer_feedback": feedback_url(request),
        # Where a signed-in person sees and downloads what is kept about them.
        "footer_data": data_url(request),
    }
