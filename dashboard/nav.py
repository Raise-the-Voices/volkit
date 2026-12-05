"""The nav bar's data: the places, the row of tools, who is signed in, and signing out.

<site-nav> reads this from any page, so it is public to anyone: the places and
the row are only for someone signed in."""

from django.conf import settings
from django.contrib.auth import logout
from django.urls import path
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import NavPlace
from .navtools import row


def initials(name):
    """The letters on the person's mark: the first of their first two names."""
    words = [w for w in (name or "").split() if w]
    return "".join(w[0] for w in words[:2]).upper()


def me_of(user):
    """Who is signed in: their name, their mark, and when they joined.

    The join date is the day the account was made, which is the day they signed
    in for the first time. The staff of this app are not volunteers, so they
    are given no badge."""
    name = user.get_full_name() or user.email or user.get_username()
    me = {"name": name, "initials": initials(name)}
    if not (user.is_staff or user.is_superuser):
        me["since"] = user.date_joined.date().isoformat()
    return me


class NavView(APIView):
    """What <site-nav> shows: the site, the places, the row of tools, and who is signed in."""

    permission_classes = [AllowAny]

    def get(self, request):
        u = request.user
        signed_in = u.is_authenticated
        places = [{"label": p.label, "url": request.build_absolute_uri(p.url)}
                  for p in NavPlace.objects.all()] if signed_in else []
        return Response({
            "site": {"name": settings.SITE_NAME, "url": request.build_absolute_uri("/")},
            "places": places,
            "me": me_of(u) if signed_in else None,
            "login_url": request.build_absolute_uri("/auth/login/"),
            "tools": row(places) if signed_in else [],
        })


class LogoutView(APIView):
    """Sign out of this dashboard app, from <site-nav> on any page, with X-Embed."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response(status=204)


urls = [
    path("nav/", NavView.as_view()),
    path("logout/", LogoutView.as_view()),
]
