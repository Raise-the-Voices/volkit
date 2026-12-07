"""The dashboard app's pages: the landing page and the dashboards.

The cards of a dashboard, and the rules for them, are in cards.py."""

from django.contrib.auth.views import redirect_to_login
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from ghost import client as ghost_client

from .cards import cards_for, load_dashboard
from .models import (App, CompanyAsk, OnboardingState, PostShare, ShareablePost,
                     Task, TaskClaim)
from .net import url_host, url_origin


def site_has_posts():
    """Whether the site's own posts are there to read.

    Ghost unset, or down, means there are none: the section then shows only
    what this person has done. A Ghost that cannot be reached is not an error
    on the page."""
    try:
        return bool(ghost_client.team_posts(4))
    except (OSError, ValueError, KeyError):
        return False


def has_news_source(app_cards):
    """Whether there is any news to show at all.

    Two sources: this app's own site posts, and the other apps' own
    components. The other apps' components decide for themselves what they
    have — this app does not ask them, and does not call their backends — so
    the column is mounted when one of them is there, and it hides itself if
    nothing comes."""
    return site_has_posts() or bool(app_cards)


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
    side, cards, app_cards, scripts = cards_for(spec, dashboard, apps, allowed)
    # The whole feed is a page of its own: it shows the news column whether or
    # not there is anything in it yet. On the dashboard, the news column is one
    # card among many, so it is there only when there is a source to read.
    feed = dashboard == "activity"
    return render(request, "dashboard/dashboard.html", {
        "dashboard": dashboard, "title": spec.get("title", dashboard),
        "cards": cards, "side_cards": side, "scripts": scripts,
        # The apps' own components that sit inside a section, each one found by
        # its id: the section renders them, with the app's own backend and page
        # on them.
        "app_cards": app_cards,
        # The "Do this next" section: an editor sees it even with no tasks yet, so
        # they can add one; a volunteer sees it only when there is something to do.
        "can_edit_tasks": request.user.is_staff,
        "has_tasks": Task.objects.filter(active=True).exists(),
        # The Amplify section: the same shape, with the posts there are to share.
        "can_edit_posts": request.user.is_staff,
        "post_count": ShareablePost.objects.filter(active=True).count(),
        # The "Ask a company to help" card inside the Amplify section: it is
        # there only when there is an ask to put to a company.
        "ask_count": CompanyAsk.objects.filter(active=True).count(),
        # The "What happened" section: it is there when there is something to
        # read — the site's own posts, the other apps' own components, or
        # something this person has done.
        "has_news": feed or has_news_source(app_cards),
        "has_activity": feed
        or TaskClaim.objects.filter(user=request.user).exists()
        or PostShare.objects.filter(user=request.user).exists()
        or OnboardingState.objects.filter(user=request.user).exists(),
    })


def amplify_post(request, pk):
    """The post's own page: the one a volunteer shares.

    It is public, because a post is made to be shared: the link has to work for
    whoever it is sent to, signed in or not. What it holds is the post's own
    facts and where the post points, and nothing of anybody else."""
    post = get_object_or_404(ShareablePost, pk=pk, active=True)
    page_url = request.build_absolute_uri(reverse("amplify-post", args=[post.id]))
    return render(request, "dashboard/amplify_post.html", {
        "post": post,
        "page_url": page_url,
        "source_host": url_host(post.source_url),
        "og_description": " · ".join(post.facts) or f"A post from {post.author}.",
        "shared": (request.user.is_authenticated
                   and PostShare.objects.filter(user=request.user, post=post).exists()),
    })
