"""The five steps of an event: what a volunteer can do for it.

A step is a Task that points at its event, so a step is claimed and finished the
way every task is, and the Tasks card shows it. Nothing here records who comes:
a volunteer's own finish is the only trace, and it is the task's.

The steps are made by an editor's explicit act (`create_event_steps`), never by
saving an event. The links a step offers are not stored: they are read from the
event (or from a setting) each time, so they cannot go stale. The steps are shown in order and are
not held to it."""

from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import CAPACITY_MAX, DESCRIPTION_MAX, TITLE_MAX, Event, Task, TaskClaim

DAY_BEFORE = "day_before"
EVENT_DAY = "event_day"

# Which link of the event a step offers.
EVENT_LINK = "url"
FUNDRAISER_LINK = "fundraiser_url"
# Not a field of the event: Ghost's page for a new post, built from VOLKIT_GHOST_URL.
GHOST_EDITOR_LINK = "ghost_editor"
GHOST_NEW_POST = "/ghost/#/editor/post"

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
    {"order": 5, "title": "Write about the speaker", "link": GHOST_EDITOR_LINK, "due": EVENT_DAY,
     "description": "Write an article about the speaker for the site, in Ghost."},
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


def day_of(event, rule):
    """The event's day, or the day before it."""
    day = timezone.localtime(event.starts_at).date()
    return day - timedelta(days=1) if rule == DAY_BEFORE else day


def due_on(event, rule):
    """The day a step is due, as a date the task accepts: the event's day, or
    the day before it, and never a day that has already gone."""
    return max(day_of(event, rule), timezone.localdate())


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
                tags=TAGS, capacity=CAPACITY_MAX, active=event.active,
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


def follow_event(event, renamed, moved):
    """Bring the steps' titles and days up to the event's, after it was changed.

    A step's day is stored as it is, gone or not: it is the event's. Finished claims
    keep their points and times."""
    for task in event.steps.all():
        step = step_for(task)
        if step is None:
            continue
        if renamed:
            task.title = step_title(step["title"], event.title)
        if moved:
            task.due_on = day_of(event, step["due"])
        if renamed or moved:
            task.save(update_fields=["title", "due_on", "updated_at"])


def closed(task):
    """Whether this is a step of an event whose day has gone. Nobody new takes it;
    a person who already holds it may still finish it, so no work done is lost."""
    return bool(task.event_id) and timezone.localtime(task.event.starts_at).date() < timezone.localdate()


def sync_step_activity(event):
    """The steps are offered only while the event is. Call it when the event is
    switched on or off, and only then: a step an editor archived stays archived
    through any other change."""
    event.steps.exclude(active=event.active).update(active=event.active)


def deactivate_steps(event):
    """Switch the steps off, before the event goes."""
    event.steps.filter(active=True).update(active=False)


def retire(event):
    """Take the event away. One whose steps nobody took is deleted; one with a
    claim is switched off and kept, as a task with a claim is, so the claims stay
    the claims of an event's steps. Answers whether it was kept."""
    with transaction.atomic():
        # Locked, as it is while its steps are made: steps made at the same moment are
        # seen here, and go off with the others.
        Event.objects.select_for_update().filter(pk=event.pk).first()
        # The steps go off first: a claim locks its task, so none is made after this.
        deactivate_steps(event)
        if TaskClaim.objects.filter(task__event=event).exists():
            Event.objects.filter(pk=event.pk).update(active=False)
            return True
        event.delete()
        return False


def link_of(event, step):
    """The link a step offers, read from the event or a setting; empty when
    there is none, and then the step is left out of what the card shows."""
    if step["link"] == GHOST_EDITOR_LINK:
        return f"{settings.VOLKIT_GHOST_URL}{GHOST_NEW_POST}" if settings.VOLKIT_GHOST_URL else ""
    return getattr(event, step["link"]) or ""


def is_offered(event, step):
    """Whether a step is offered for the event: it has a link to give. The one
    rule that leaves a step out of the list and out of what an editor can make."""
    return bool(step) and bool(link_of(event, step))


def step_for(task):
    """The fixed step a task is, by its order; None for anything else."""
    return next((s for s in STEPS if s["order"] == task.order), None)
