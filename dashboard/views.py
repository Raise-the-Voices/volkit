"""The dashboard app's pages: the landing page and the dashboards.

The cards of a dashboard, and the rules for them, are in cards.py."""

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import render

from .cards import cards_for, load_dashboard
from .models import App
from .net import url_origin


def site(request):
    return {"site_name": settings.SITE_NAME}


def home(request):
    if not request.user.is_authenticated:
        return render(request, "dashboard/landing.html")
    return dashboard(request)


def dashboard(request, dashboard="home"):
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), "/auth/login/")
    spec = load_dashboard(dashboard)
    apps = {a.slug: a for a in App.objects.order_by("name")}
    allowed = {url_origin(a.embed_url) for a in apps.values() if a.embed_url}
    cards, scripts = cards_for(spec, dashboard, apps, allowed)
    return render(request, "dashboard/dashboard.html", {
        "dashboard": dashboard, "title": spec.get("title", dashboard),
        "cards": cards, "scripts": scripts, "apps": list(apps.values()),
    })
