"""The dashboard app's pages: the landing page, the dashboards, a task's own page,
and the staff's list of what has been done.

The cards of a dashboard, and the rules for them, are in cards.py."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from ghost import client as ghost_client

from . import amplify, events, linkedtrust
from .projects import active_projects
from .cards import cards_for, load_dashboard
from .cases import stale_cases
from .certificates import certificate_progress, certificates, open_requests
from .models import (BoardClaim, CERT_LINK_MAX, CERT_REASON_MAX, LEVEL_LABELS, App, CertificateRequest, CompanyAsk,
                     OnboardingState, PostShare, ShareablePost, Task, TaskClaim)
from .net import url_host, url_origin
from .expiry import held_until, release_expired
from .onboarding import onboarding
from .people import BATCH_LIMIT, EXACT_EMAIL, add_person, board_on, crm_on, handoff_message, parse_emails
from .session import name_of
from .team import my_team
from . import tasks as task_views
from .tasks import board_url, past_due, standing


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
    nothing comes. A card of this app's own that sits in a section (one with a
    script of its own and no app) is not another app's news."""
    return site_has_posts() or any(card.get("app") for card in app_cards.values())


def home(request):
    if not request.user.is_authenticated:
        return render(request, "dashboard/landing.html")
    # A volunteer whose list is not finished works through it before the rest of
    # the page. The rule is read from the ticks, so a volunteer who finished
    # before this existed lands on the dashboard, with nothing backfilled.
    if not onboarding(request.user)["certificate"]["ready"]:
        return redirect("onboarding")
    return dashboard(request)


def onboarding_page(request):
    """The steps of the onboarding list, on a page of their own.

    The volunteer comes here to work through the list, so it is a focused page:
    the steps, the tree, the boxes and the certificate. The dashboard keeps the
    steps as a reference, beside the rest of the work.

    The page never sends the volunteer away: whoever comes here stays, whether
    the list is finished or not. Only `/` decides where a volunteer goes."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), "/auth/login/")
    facts = onboarding(request.user)
    return render(request, "dashboard/onboarding.html", {
        "title": "Getting started",
        "steps": facts["steps"],
        "done": facts["done"],
        "total": facts["total"],
        "ready": facts["certificate"]["ready"],
    })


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
        # "Something to do" is either list: the board's tasks or this app's own.
        "can_edit_tasks": request.user.is_staff,
        "has_tasks": Task.objects.filter(active=True).exists() or bool(task_views.board_tasks())
        # A claim waiting for "I finished it": the board may have closed its item.
        or (task_views.board_is_on()
            and BoardClaim.objects.filter(user=request.user, done_at__isnull=True).exists()),
        # The Amplify section: the same shape, with the posts there are to share.
        "can_edit_posts": request.user.is_staff,
        "post_count": amplify.waiting(),
        # The "Upcoming events" card: the same shape, with the events to come.
        "can_edit_events": request.user.is_staff,
        "event_count": events.waiting(),
        # The "Active projects" card: the board's projects with open work, from
        # the read "Do this next" already makes. Unset or down: none, card hides.
        "active_projects": active_projects(),
        "board_url": board_url(),
        # The "Ask a company to help" card inside the Amplify section: it is
        # there only when there is an ask to put to a company.
        "ask_count": CompanyAsk.objects.filter(active=True).count(),
        # The cards that say what is waiting: the certificates this person has
        # earned or is working toward, the cases that need a voice, and the
        # team they are on. The server says which of them have something to
        # show, so a card with nothing never flashes a placeholder and then
        # goes.
        "has_certificates": bool(certificates(request.user)),
        # What the staff have to do: the asks for a certificate nobody has issued.
        # Read for the staff only, so a volunteer's page makes no such query and
        # the card is not in their HTML at all.
        "cert_requests_waiting": open_requests() if request.user.is_staff else 0,
        "has_cases": bool(stale_cases()),
        # An editor keeps the team card with an empty team: the card is where
        # the first member is put on it.
        "has_team": bool(my_team(request)) or request.user.is_staff,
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


def task_status(claim, holder_name, is_holder):
    """What the page says about the task's state, in one line.

    The holder's name is shown when it is known. A holder with no name at all
    is "another volunteer": a name is never made up."""
    if claim is None:
        return "Free. Nobody has taken this task on."
    if is_holder:
        return "You finished this task." if claim.completed_at else "You have this task."
    if claim.completed_at:
        return f"Done by {holder_name}." if holder_name else "Done by another volunteer."
    if holder_name:
        return f"Taken by {holder_name}."
    return "Taken by another volunteer."


def group_status(is_holder, is_done, full):
    """The same line for a task of several places: only what the reader did, and
    whether there is room. Nobody else is named."""
    if is_holder:
        return "You finished this task." if is_done else "You have this task."
    return "Full. Every place is taken." if full else "There is room: you can take this task."


def task_page(request, pk):
    """The task's own page: what the volunteer is to do, and what they can do with it.

    It is not public, like a post's page is: the page says who holds the task
    and whether it is done, and that is other people's business too. A visitor
    who is not signed in is sent to the sign-in page."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), "/auth/login/")
    task = get_object_or_404(Task, pk=pk)
    claim_days = release_expired()
    claims = list(TaskClaim.objects.filter(task=task).select_related("user"))
    # An archived task is not offered any more. It opens only for someone who
    # holds a claim on it, so they can still read what they did; for anyone
    # else it is not there.
    if not task.active and not any(c.user_id == request.user.id for c in claims):
        raise Http404
    stand = standing(task, claims, request.user)
    group = task.capacity > 1
    # A task of one place says who holds it. A task of several says no name.
    claim = None if group else (claims[0] if claims else None)
    certificate = task.certificate if task.certificate and task.certificate.active else None
    holder = claim.user if claim else None
    holder_name = name_of(holder) if holder else ""
    is_holder = stand["claimed"]
    return render(request, "dashboard/task.html", {
        "task": task,
        "group": group,
        "taken": stand["taken"],
        "done_count": stand["done_count"],
        "full": stand["full"],
        "overdue": stand["overdue"],
        "past_due": past_due(task),
        "holder_name": holder_name,
        "is_holder": is_holder,
        "is_held": claim is not None,
        "is_done": stand["completed"],
        "held_until": next((held_until(c.created_at, task.claim_days or claim_days) for c in claims
                            if c.user_id == request.user.id and not c.completed_at), None),
        "archived": not task.active,
        "status": ("This task is archived. " if not task.active else "") + (
            group_status(is_holder, stand["completed"], stand["full"]) if group
            else task_status(claim, holder_name, is_holder)),
        "board_host": url_host(task.url),
        "board_url": board_url(),
        # The certificate the task counts toward, and the volunteer's own
        # progress on it: how many of its tasks they have done. Nobody else's
        # progress is shown. A task with no certificate says nothing of one.
        "certificate": certificate,
        "progress": certificate_progress(request.user, certificate) if certificate else None,
    })


def completions_page(request):
    """What the staff can see: the tasks that have been done, and who did them.

    The staff of this app are the ones who may change the tasks, so the check
    is the same one they have everywhere else: `is_staff` on this host's own
    account. A volunteer who finds this address gets nothing."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), "/auth/login/")
    if not request.user.is_staff:
        raise PermissionDenied
    claims = (TaskClaim.objects.filter(completed_at__isnull=False)
              .select_related("user", "task")
              .order_by("-completed_at"))
    # The name of the person who did each task, as this app calls a person.
    rows = [{"claim": claim, "who": name_of(claim.user)} for claim in claims]
    return render(request, "dashboard/completions.html", {
        "rows": rows,
    })


def certificate_requests_page(request):
    """What the staff review: who asked for a certificate, and the tasks they
    finished for it. The staff paste the link to the certificate and issue it.

    The names of the tasks are the review point: the staff read what was done
    before they say it was enough. The same check as the list of what has been
    done: `is_staff` on this host's own account."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), "/auth/login/")
    if not request.user.is_staff:
        raise PermissionDenied
    asked = list(CertificateRequest.objects.select_related("user", "certificate", "issued_by"))
    finished = {}
    claims = (TaskClaim.objects
              .filter(completed_at__isnull=False, user__in={a.user_id for a in asked},
                      task__certificate__in={a.certificate_id for a in asked})
              .select_related("task").order_by("completed_at"))
    for claim in claims:
        finished.setdefault((claim.user_id, claim.task.certificate_id), []).append(claim.task.title)
    # A level is earned by points in all, from any finished task: those are what is reviewed.
    in_all = {}
    for claim in (TaskClaim.objects
                  .filter(completed_at__isnull=False, user__in={a.user_id for a in asked if a.level})
                  .select_related("task").order_by("completed_at")):
        in_all.setdefault(claim.user_id, []).append(
            f"{claim.task.title} ({claim.points} point{'' if claim.points == 1 else 's'})")
    # Work from the board earns points toward a level too, so the staff read it beside the rest.
    for claim in (BoardClaim.objects
                  .filter(done_at__isnull=False, user__in={a.user_id for a in asked if a.level})
                  .order_by("done_at")):
        in_all.setdefault(claim.user_id, []).append(
            f"Task board: {claim.title} [{claim.item.removeprefix('board:')}] "
            f"({claim.points} point{'' if claim.points == 1 else 's'})")
    rows = [{"request": a, "who": name_of(a.user), "by": name_of(a.issued_by) if a.issued_by else "",
             "level": LEVEL_LABELS.get(a.level, ""),
             "tasks": in_all.get(a.user_id, []) if a.level else finished.get((a.user_id, a.certificate_id), [])}
            for a in asked]
    return render(request, "dashboard/certificate_requests.html", {
        "open": [r for r in rows if not r["request"].issued_at and not r["request"].rejected_at],
        "rejected": sorted((r for r in rows if r["request"].rejected_at),
                           key=lambda r: r["request"].rejected_at, reverse=True),
        "reason_max": CERT_REASON_MAX,
        "issued": sorted((r for r in rows if r["request"].issued_at),
                         key=lambda r: r["request"].issued_at, reverse=True),
        "link_max": CERT_LINK_MAX,
        "linkedtrust": linkedtrust.on(),
    })


def completion_delete(request, pk):
    """Take a task off the board: the staff's own way of retiring a done task.

    The task is archived (`active=False`), not deleted: nobody is offered it any
    more, and the claim stays, so what was finished still counts toward points
    and a certificate. A form posts here; the page it comes from is the staff's
    list of what has been done."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), "/auth/login/")
    if not request.user.is_staff:
        raise PermissionDenied
    claim = get_object_or_404(TaskClaim, pk=pk)
    Task.objects.filter(pk=claim.task_id).update(active=False)
    return redirect("task-completions")


def people_page(request):
    """Where an admin adds people: emails in, and each one can start everywhere.

    The staff of this app are its admins. What happened in each place is shown
    per person, and the one link to send them, so nobody has to ask."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), "/auth/login/")
    if not request.user.is_staff:
        raise PermissionDenied
    results, rejected, over, typed = [], [], [], ""
    if request.method == "POST":
        typed = request.POST.get("emails", "")
        admin = request.POST.get("admin") == "on"
        emails, rejected, over = parse_emails(typed)
        results = [{"email": e, "steps": add_person(e, admin=admin)} for e in emails]
        if not rejected and not over:
            typed = ""
    start = settings.VOLKIT_PUBLIC_URL or request.build_absolute_uri("/").rstrip("/")
    for r in results:
        # A message only for a person who can sign in here: the VolKit step is
        # the first, and it is the one that makes that so.
        r["message"] = (handoff_message(settings.SITE_NAME, start + "/", r["email"])
                        if r["steps"][0].ok else "")
    return render(request, "dashboard/people.html", {
        "results": results, "rejected": rejected, "over": over, "typed": typed,
        "start_url": start + "/",
        "batch_limit": BATCH_LIMIT,
        "exact_email": EXACT_EMAIL,
        "places": [p for p, on in (("CRM (Elm)", crm_on()), ("Task board", board_on())) if on],
        "admins": get_user_model().objects.filter(is_staff=True).order_by("email"),
    })
