"""The dashboard app's pages: the landing page, the dashboards, a task's own page,
and the staff's list of what has been done.

The cards of a dashboard, and the rules for them, are in cards.py."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Case, IntegerField, Value, When
from django.db.models.functions import Coalesce
from django.http import Http404, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone


from ghost import client as ghost_client

from . import amplify, deletions, followup, linkedtrust, newcomer, progress
from .backups import last_backup
from .event_steps import closed
from .projects import active_projects
from .cards import cards_for, load_dashboard
from .certificates import open_requests, toward
from .models import (BoardClaim, CERT_LINK_MAX, CERT_REASON_MAX, LEVEL_LABELS, App, CertificateRequest,
                     PostShare, ShareablePost, Task, TaskClaim)
from .navtools import guide_url
from .net import url_host, url_origin
from .expiry import held_until, last_day, release_expired
from .onboarding import onboarding
from .people import (BATCH_LIMIT, EXACT_EMAIL, PAGE_BUDGET, Batch, add_person, board_on, crm_on,
                     handoff_message, parse_emails)
from .session import name_for, name_of, to_sign_in, unsent
from .board import board_down
from .tasks import board_is_on, board_url, open_to_all, past_due, standing, step_link


def home(request):
    if not request.user.is_authenticated:
        return render(request, "dashboard/landing.html", {"guide_url": guide_url()})
    # A volunteer whose list is not finished works through it before the rest of
    # the page. The rule is read from the ticks, so a volunteer who finished
    # before this existed lands on the dashboard, with nothing backfilled.
    if not onboarding(request.user)["certificate"]["ready"]:
        return redirect("onboarding")
    return dashboard(request)


# The public pages, and the files they are drawn with. Everything else is closed in one
# line, so no other address is named here. A shared post is open to be read, for the previews
# of the places it is shared to, and so its own "noindex" is seen: it is kept out of search.
ROBOTS = """User-agent: *
Allow: /$
Allow: /amplify/
Allow: /static/
Disallow: /
"""


def robots(request):
    """What a robot may read: the front page and the shared posts."""
    return HttpResponse(ROBOTS, content_type="text/plain; charset=utf-8")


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
    # In their first days a person sees the first cards, and a line that says the rest are coming.
    spec, to_come = newcomer.first_cards(load_dashboard(dashboard), request.user, dashboard)
    apps = {a.slug: a for a in App.objects.order_by("name")}
    allowed = {url_origin(a.embed_url) for a in apps.values() if a.embed_url}
    side, cards, app_cards, scripts = cards_for(spec, dashboard, apps, allowed)
    # What the board and Ghost said on this request, so a card can tell "nothing"
    # from "not set up" and from "cannot be reached". These two read first.
    projects, posts = active_projects(), amplify.waiting(request.user)
    return render(request, "dashboard/dashboard.html", {
        "board_off": not board_is_on(), "board_down": board_down(),
        "ghost_down": ghost_client.content_down(),
        "ghost_off": not ghost_client.content_on(),
        "dashboard": dashboard, "title": spec.get("title", dashboard),
        "cards_to_come": to_come, "newcomer_days": newcomer.NEW_DAYS,
        "cards": cards, "side_cards": side, "scripts": scripts,
        # The apps' own components that sit inside a section, each one found by
        # its id: the section renders them, with the app's own backend and page
        # on them.
        "app_cards": app_cards,
        # No section leaves the page: one with nothing to show says so itself.
        "can_edit_tasks": request.user.is_staff,
        # The Amplify section: the posts this person has not shared yet, for its count.
        "can_edit_posts": request.user.is_staff,
        "post_count": posts,
        # The "Upcoming events" card.
        "can_edit_events": request.user.is_staff,
        # The "Active projects" card: the board's projects with open work, from
        # the read "Do this next" already makes.
        "active_projects": projects,
        "board_url": board_url(),
        # What the staff have to do: the asks for a certificate nobody has issued.
        # Read for the staff only, so a volunteer's page makes no such query and
        # the row that says it is not in their HTML at all.
        "cert_requests_waiting": open_requests() if request.user.is_staff else 0,
        # The people who are new: somebody of the team says hello to each.
        "to_welcome": followup.to_welcome() if request.user.is_staff else 0,
        "last_backup": last_backup() if request.user.is_staff else None,
        # The account deletions people asked for: a superuser carries them out.
        "deletions_waiting": deletions.waiting() if request.user.is_superuser else 0,
    })


def amplify_post(request, pk):
    """The post's own page: the one a volunteer shares.

    It is public, because a post is made to be shared: the link has to work for
    whoever it is sent to, signed in or not. What it holds is the post's own
    facts and where the post points, and nothing of anybody else."""
    # A link that was shared never turns into a bare error: a post that is off
    # the board, or removed, says so and shows nothing of what it held.
    post = ShareablePost.objects.filter(pk=pk).first()
    if post is None or not post.active:
        return render(request, "dashboard/amplify_gone.html", status=410 if post else 404)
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

    The holder's name is shown when it is known. A holder with no name
    is "another volunteer": a name is never made up, and an email is never told."""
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
    over = closed(task) and not stand["claimed"]
    group = task.capacity > 1
    # A task of one place says who holds it. A task of several says no name.
    claim = None if group else (claims[0] if claims else None)
    certificate = task.certificate if task.certificate and task.certificate.active else None
    holder = claim.user if claim else None
    holder_name = name_for(request.user, holder)
    is_holder = stand["claimed"]
    until = next((held_until(c.created_at, task.claim_days or claim_days) for c in claims
                  if c.user_id == request.user.id and not c.completed_at), None)
    return render(request, "dashboard/task.html", {
        "task": task,
        "group": group,
        "taken": stand["taken"],
        "done_count": stand["done_count"],
        "full": stand["full"],
        # As many places as a task can have: the count is not shown.
        "open_to_all": open_to_all(task),
        "overdue": stand["overdue"],
        "past_due": past_due(task),
        "holder_name": holder_name,
        "is_holder": is_holder,
        "is_held": claim is not None,
        "is_done": stand["completed"],
        "held_until": until,
        # Not for an archived task: it cannot be finished any more.
        "last_day": task.active and last_day(until),
        "archived": not task.active,
        "over": over,
        # The reader's own claim: when they took it and when they finished.
        "mine": next((c for c in claims if c.user_id == request.user.id), None),
        "status": ("This task is archived. " if not task.active else "") + (
            "This event is over; the task is closed." if over else
            group_status(is_holder, stand["completed"], stand["full"]) if group
            else task_status(claim, holder_name, is_holder)),
        "board_host": url_host(task.url),
        "board_url": board_url(),
        # An event's step: where the work is done, as the events card links it.
        # Not for a closed step nobody here took: there is nothing left to do.
        "step_link": None if over else step_link(task),
        # The certificate the task counts toward, and how far the volunteer is
        # from it, in the certificate's own terms: points to the next level, or
        # how many of its tasks they have done. Nobody else's progress is
        # shown. A task with no certificate says nothing of one.
        "certificate": certificate,
        "toward": toward(request.user, certificate) if certificate else "",
    })


# How many rows a staff list shows on one page.
STAFF_PAGE_SIZE = 50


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
              .order_by("-completed_at", "-pk"))
    page = Paginator(claims, STAFF_PAGE_SIZE).get_page(request.GET.get("page"))
    # The name of the person who did each task, as this app calls a person.
    rows = [{"claim": claim, "who": name_of(claim.user)} for claim in page]
    return render(request, "dashboard/completions.html", {
        "rows": rows,
        "page_obj": page,
    })


def progress_page(request):
    """What the staff read to see how volunteers do: the numbers, and one group of people at a
    time: those behind a number, or those who need a follow-up. The check is the one of the
    other staff pages, and it runs before anything about people is read."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), "/auth/login/")
    if not request.user.is_staff:
        raise PermissionDenied
    now = timezone.now()
    group = followup.group_of(request.GET.get("group"))
    page = Paginator(group.listed(now), STAFF_PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request, "dashboard/progress.html", {
        "n": progress.numbers(now), "return_days": progress.RETURN_DAYS, "week_days": progress.FIRST_WEEK_DAYS,
        "group": group, "tabs": followup.tabs(now),
        "rows": [followup.row(user, now) for user in page], "page_obj": page,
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
    # What waits comes first, then the rejected, then the issued, so nothing that waits
    # is behind them on a later page. Each kind is newest first.
    page = Paginator(
        CertificateRequest.objects.select_related("user", "certificate", "issued_by").order_by(
            Case(When(issued_at__isnull=False, then=Value(2)), When(rejected_at__isnull=False, then=Value(1)),
                 default=Value(0), output_field=IntegerField()),
            Coalesce("issued_at", "rejected_at", "requested_at").desc(), "-pk"),
        STAFF_PAGE_SIZE).get_page(request.GET.get("page"))
    asked = list(page)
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
        "rejected": [r for r in rows if r["request"].rejected_at],
        "reason_max": CERT_REASON_MAX,
        "issued": [r for r in rows if r["request"].issued_at],
        "page_obj": page,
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
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    claim = get_object_or_404(TaskClaim, pk=pk)
    Task.objects.filter(pk=claim.task_id).update(active=False)
    # Back to the page of the list the press was on.
    page = request.GET.get("page", "")
    back = reverse("task-completions")
    return redirect(f"{back}?page={page}" if page.isdecimal() and page.isascii() else back)


def people_page(request):
    """Where an admin adds people: emails in, and each one can start everywhere.

    The staff of this app are its admins, and any of them adds volunteers. Only a
    superuser makes another admin: it opens the CRM and the task board as well. What happened in each place is shown
    per person, and the one link to send them, so nobody has to ask."""
    if not request.user.is_authenticated:
        return to_sign_in(request)
    if not request.user.is_staff:
        raise PermissionDenied
    results, rejected, over, waiting, typed, admin = [], [], [], [], "", False
    if request.method == "POST":
        typed = request.POST.get("emails", "")
        admin = request.POST.get("admin") == "on"
        # Refused before anyone is added, not quietly turned into a volunteer.
        if admin and not request.user.is_superuser:
            raise PermissionDenied
        emails, rejected, over = parse_emails(typed)
        batch = Batch(PAGE_BUDGET)
        for n, email in enumerate(emails):
            if batch.over():
                waiting = emails[n:]
                break
            results.append({"email": email, "steps": add_person(email, admin=admin, batch=batch)})
        if waiting:
            # Only who is left, so pressing Add again carries on from there.
            typed = "\n".join(waiting + over + rejected)
        elif not rejected and not over:
            typed = ""
    start = settings.VOLKIT_PUBLIC_URL or request.build_absolute_uri("/").rstrip("/")
    for r in results:
        # A message only for a person who can sign in here: the VolKit step is
        # the first, and it is the one that makes that so.
        r["message"] = (handoff_message(settings.SITE_NAME, start + "/", r["email"])
                        if r["steps"][0].ok else "")
    return render(request, "dashboard/people.html", {
        "results": results, "rejected": rejected, "over": over, "typed": typed,
        "waiting": waiting,
        "unsent": unsent(request),
        # The addresses still in the box were to be admins, so the box is still ticked.
        "admin_ticked": admin and bool(typed),
        "start_url": start + "/",
        "batch_limit": BATCH_LIMIT,
        "exact_email": EXACT_EMAIL,
        "places": [p for p, on in (("CRM (Elm)", crm_on()), ("Task board", board_on())) if on],
        "admins": get_user_model().objects.filter(is_staff=True).order_by("email"),
    })
