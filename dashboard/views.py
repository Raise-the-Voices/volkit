"""The dashboard app's pages: the landing page and the dashboards.

The cards of a dashboard, and the rules for them, are in cards.py."""

from django.contrib.auth.views import redirect_to_login
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from .cards import cards_for, load_dashboard
from .models import App, PostShare, ShareablePost, Task
from .net import url_host, url_origin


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
    side, cards, scripts = cards_for(spec, dashboard, apps, allowed)
    return render(request, "dashboard/dashboard.html", {
        "dashboard": dashboard, "title": spec.get("title", dashboard),
        "cards": cards, "side_cards": side, "scripts": scripts,
        # The "Do this next" section: an editor sees it even with no tasks yet, so
        # they can add one; a volunteer sees it only when there is something to do.
        "can_edit_tasks": request.user.is_staff,
        "has_tasks": Task.objects.filter(active=True).exists(),
        # The Amplify section: the same shape, with the posts there are to share.
        "can_edit_posts": request.user.is_staff,
        "post_count": ShareablePost.objects.filter(active=True).count(),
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
