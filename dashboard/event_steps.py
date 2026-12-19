"""The four steps of an event: what a volunteer can do for it.

A step is a Task that points at its event, so a step is claimed and finished the
way every task is, and the Tasks card shows it. Nothing here records who comes:
a volunteer's own finish is the only trace, and it is the task's.

The steps are made by an editor's explicit act (`create_event_steps`), never by
saving an event. The links a step offers are not stored: they are read from the
event each time, so they cannot go stale. The steps are shown in order and are
not held to it."""

from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import CAPACITY_MAX, DESCRIPTION_MAX, TITLE_MAX, Event, Task

DAY_BEFORE = "day_before"
EVENT_DAY = "event_day"

# Which link of the event a step offers.
EVENT_LINK = "url"
FUNDRAISER_LINK = "fundraiser_url"

# The steps, in the order they are offered. The text is fixed; the description
# says what to do and never what to say (Amplify: links and facts, no words to post).
STEPS = (
    {"order": 1, "title": "Share the event", "link": EVENT_LINK, "due": DAY_BEFORE,
     "description": "Share the event's link with the people you know."},
    {"order": 2, "title": "Invite your friends", "link": EVENT_LINK, "due": DAY_BEFORE,
     "description": "Send the event's link to friends who would want to come."},
    {"order": 3, "title": "Post about the event live", "link": EVENT_LINK, "due": EVENT_DAY,
     "description": "While the event is on, post its link, the speaker's name and the date."},
    {"order": 4, "title": "Support the speaker", "link": FUNDRAISER_LINK, "due": EVENT_DAY,
     "description": "Visit the speaker's fundraiser page."},
)

# The one label every step carries, so the task passes the model's own checks.
TAGS = ["Event"]

_ELLIPSIS = "…"


def step_title(fixed, event_title):
    """"Share the event: <title>", held to the Task title limit. The fixed part
    is never cut; the event's title gives way."""
    room = TITLE_MAX - len(fixed) - len(": ")
    if room <= 0:
        return fixed[:TITLE_MAX]
    name = event_title.strip()
    if len(name) > room:
        name = name[:max(room - len(_ELLIPSIS), 0)].rstrip() + _ELLIPSIS
    return f"{fixed}: {name}"


def due_on(event, rule):
    """The day a step is due, as a date the task accepts: the event's day, or
    the day before it, and never a day that has already gone."""
    day = timezone.localtime(event.starts_at).date()
    if rule == DAY_BEFORE:
        day -= timedelta(days=1)
    return max(day, timezone.localdate())


def offered(event, step):
    """Whether a step is on offer: the event is, and the step has a link to go to.
    A step with nowhere to go stays off until the event has the link."""
    return bool(event.active and link_of(event, step))


def _make_step(event, step):
    """Make one step; return it, and whether this call made it.

    The database holds one step per (event, order). If a concurrent request made
    it first, the insert is refused: the step that won is read back and returned
    as existing. An IntegrityError with no such step is some other fault, and
    is raised again."""
    try:
        with transaction.atomic():
            return Task.objects.create(
                event=event, order=step["order"],
                title=step_title(step["title"], event.title),
                description=step["description"][:DESCRIPTION_MAX],
                tags=TAGS, capacity=CAPACITY_MAX, active=offered(event, step),
                due_on=due_on(event, step["due"]), url=""), True
    except IntegrityError:
        existing = Task.objects.filter(event=event, order=step["order"]).first()
        if existing is None:
            raise
        return existing, False


def create_event_steps(event):
    """Make the steps the event does not have yet, and return all of its steps.

    Steps are matched by (event, order): a second call makes none, and a partial
    set gets only what is missing. The second value is how many were made."""
    made = 0
    with transaction.atomic():
        # The event's row is locked, so two editors who press at once are taken in turn.
        locked = Event.objects.select_for_update().get(pk=event.pk)
        have = set(Task.objects.filter(event=locked).values_list("order", flat=True))
        for step in STEPS:
            if step["order"] in have:
                continue
            made += _make_step(locked, step)[1]
    return list(Task.objects.filter(event=event).order_by("order", "id")), made


def sync_step_activity(event):
    """The steps are offered only while the event is, and a step only while the
    event has the link it offers. Matched by (event, order), as the titles are."""
    for step in STEPS:
        want = offered(event, step)
        event.steps.filter(order=step["order"]).exclude(active=want).update(active=want)


def refresh_step_titles(event):
    """The steps carry the event's title, so a new title goes onto them.

    Only the four fixed steps are touched, matched by (event, order), and only
    their title: the description, the day, the completion records and any task
    this code did not make stay as they are."""
    for step in STEPS:
        title = step_title(step["title"], event.title)
        event.steps.filter(order=step["order"]).exclude(title=title).update(title=title)


def deactivate_steps(event):
    """Switch the steps off, before the event goes."""
    event.steps.filter(active=True).update(active=False)


def link_of(event, step):
    """The link a step offers, read from the event; empty when there is none."""
    return getattr(event, step["link"]) or ""


def step_for(task):
    """The fixed step a task is, by its order; None for anything else."""
    return next((s for s in STEPS if s["order"] == task.order), None)
