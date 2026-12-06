"""The nav bar's data: the places, who is signed in, and signing out.

<site-nav> reads this from any page, so it is public to anyone: the places are
only for someone signed in."""

from django.conf import settings
from django.contrib.auth import logout
from django.urls import path
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import NavPlace


class NavView(APIView):
    """What <site-nav> shows: the places, and who is signed in."""

    permission_classes = [AllowAny]

    def get(self, request):
        u = request.user
        signed_in = u.is_authenticated
        return Response({
            "site": {"name": settings.SITE_NAME, "url": request.build_absolute_uri("/")},
            "places": [{"label": p.label, "url": request.build_absolute_uri(p.url)}
                       for p in NavPlace.objects.all()] if signed_in else [],
            "me": {"name": u.get_full_name() or u.email} if signed_in else None,
            "login_url": request.build_absolute_uri("/auth/login/"),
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
