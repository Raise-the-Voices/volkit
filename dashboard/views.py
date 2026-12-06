"""The dashboard app's pages: the landing page and the dashboards.

The cards of a dashboard, and the rules for them, are in cards.py."""

from django.contrib.auth.views import redirect_to_login
from django.shortcuts import render

from .cards import cards_for, load_dashboard
from .models import App, ShareablePost, Task
from .net import url_origin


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
        "cards": cards, "scripts": scripts,
        # The "Do this next" section: an editor sees it even with no tasks yet, so
        # they can add one; a volunteer sees it only when there is something to do.
        "can_edit_tasks": request.user.is_staff,
        "has_tasks": Task.objects.filter(active=True).exists(),
        # The Amplify section: the same shape, with the posts there are to share.
        "can_edit_posts": request.user.is_staff,
        "post_count": ShareablePost.objects.filter(active=True).count(),
    })
