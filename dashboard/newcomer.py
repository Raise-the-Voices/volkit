"""The home page of a new volunteer: the first cards, and the rest over time.

The home dashboard has a dozen cards. Somebody in their first days sees the ones the dashboard
file marks "newcomer", and one line under them that says the rest are coming, with a button
that shows them now. Everybody else sees every card.

A person is new until the first of these: they finish a task, NEW_DAYS have passed since their
first sign-in, or they press the button. Nothing but that press is stored, and a saved
arrangement is only read: a card the person has already placed or hidden is always there."""

from datetime import timedelta

from django.contrib.auth.views import redirect_to_login
from django.db.models import Exists, OuterRef
from django.http import HttpResponseNotAllowed
from django.shortcuts import redirect
from django.utils import timezone

from . import progress
from .models import DashLayout, OnboardingState

# How long after the first sign-in the whole page is there, whatever the person did.
NEW_DAYS = 14


def is_new(user, now=None) -> bool:
    """Whether the person is in their first days. One query. The staff never are, and nor is
    somebody whose first sign-in was not recorded."""
    since = (now or timezone.now()) - timedelta(days=NEW_DAYS)
    asked = OnboardingState.objects.filter(user=OuterRef("pk"), all_cards_at__isnull=False)
    return (progress.signed_in()
            .filter(~progress.FINISHED, ~Exists(asked), pk=user.pk, milestone__first_signed_in_at__gt=since)
            .exists())


def arranged(user, dashboard) -> set[str]:
    """The cards the person has placed or hidden themselves."""
    row = DashLayout.objects.filter(user=user, dashboard=dashboard).first()
    layout = row.layout if row and isinstance(row.layout, dict) else {}
    items, hidden = layout.get("items"), layout.get("hidden")
    return (set(items) if isinstance(items, dict) else set()) | {
        c for c in (hidden if isinstance(hidden, list) else []) if isinstance(c, str)}


def first_cards(spec, user, dashboard) -> tuple[dict, int]:
    """The dashboard file as this person sees it, and how many cards are still to come. A
    file that marks no card "newcomer" is the same for everybody. A part inside a section is
    not a card, and stays."""
    cards = spec.get("cards", [])
    if not any(c.get("newcomer") for c in cards) or not is_new(user):
        return spec, 0
    mine = arranged(user, dashboard)
    # "newcomer_w": the width of a card whose neighbour in the row is still to come. "own_w"
    # is the one the grid saves for it, so an arrangement made now fits the whole page later.
    shown = [{**c, "w": c["newcomer_w"], "own_w": c["w"]} if c.get("newcomer_w") else c
             for c in cards if c.get("newcomer") or c.get("in_section") or c.get("id") in mine]
    return {**spec, "cards": shown}, len(cards) - len(shown)


def show_all(request):
    """The person's own press on "Show the other cards now". The first time is kept."""
    if not request.user.is_authenticated:
        return redirect_to_login("/", "/auth/login/")
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    state, _ = OnboardingState.objects.get_or_create(user=request.user)
    if state.all_cards_at is None:
        state.all_cards_at = timezone.now()
        # Not updated_at: the activity list dates the ticked steps by it.
        state.save(update_fields=["all_cards_at"])
    return redirect("home")
