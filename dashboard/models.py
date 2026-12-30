"""The dashboard app's data: sign-in ids, which apps' web components it shows, the nav, how
each person arranged each dashboard, and the tasks a volunteer can pick up. Nothing else
lives here (CONTRACT.md section 8).
Who may see what is decided by each app's own backend, never here."""

import re
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

# The limits a task has. They are written down once here, and the browser's form
# holds to the same numbers (dashboard/static/next/schema.mjs): a test holds the
# two together.
TITLE_MAX = 120
DESCRIPTION_MAX = 1000
TEAM_MAX = 60
TAG_MAX = 24
TAGS_MAX = 5
MINUTES_MIN = 1
MINUTES_MAX = 480
CAPACITY_MIN = 1
CAPACITY_MAX = 500
POINTS_MIN = 1
POINTS_MAX = 100
# How many days an unfinished claim is held.
CLAIM_DAYS_MIN = 1
CLAIM_DAYS_MAX = 365
CLAIM_DAYS_DEFAULT = 5
# Why a certificate request was turned down.
CERT_REASON_MAX = 300
CERT_SLUG_MAX = 50

# The limits a post has. They are written down once here, and the browser's form
# holds to the same numbers (dashboard/static/amplify/schema.mjs): a test holds the
# two together.
AUTHOR_MAX = 80
INITIALS_MAX = 4
HANDLE_MAX = 60
SUMMARY_MAX = 300
FACT_MAX = 60
FACTS_MAX = 5
URL_MAX = 200

# The limits an ask has. They are written down once here, and the browser's form
# holds to the same numbers (dashboard/static/ask/schema.mjs): a test holds the
# two together.
COMPANY_MAX = 120
ASK_FACT_MAX = 60
ASK_FACTS_MAX = 6
QUOTE_MAX = 1200
ASK_URL_MAX = 200
REGION_MAX = 80
REASON_MAX = 300
DRAFT_MAX = 1200

# The limits an event has. They are written down once here, and the browser's form
# holds to the same numbers (dashboard/static/events/schema.mjs): a test holds the
# two together.
EVENT_TITLE_MAX = 120
EVENT_SPEAKER_MAX = 80
EVENT_PLACE_MAX = 200
EVENT_URL_MAX = 200


# The limits a certificate has. The link the staff paste when they issue one is
# written down once here; the endpoint and the page hold to the same number.
CERT_NAME_MAX = 80
CERT_DESCRIPTION_MAX = 200
CERT_TASKS_MIN = 1
CERT_TASKS_MAX = 100
CERT_LINK_MAX = 300
CERT_POINTS_MIN = 1
CERT_POINTS_MAX = 10000
# The levels of a certificate, lowest first. The names and their order are code; the
# points each one takes are the admin's (Certificate.silver_points and the others).
LEVELS = ("silver", "gold", "platinum")
LEVEL_LABELS = {"silver": "Silver", "gold": "Gold", "platinum": "Platinum"}


def https_only(value):
    """A link a volunteer follows: https, nothing else."""
    if value and not value.startswith("https://"):
        raise ValidationError("Use a link that starts with https://.")


def tags_are_small(value):
    """The tags of a task: a few short labels."""
    if not isinstance(value, list) or len(value) > TAGS_MAX:
        raise ValidationError(f"{TAGS_MAX} tags at most.")
    for tag in value:
        if not isinstance(tag, str) or not tag.strip() or len(tag) > TAG_MAX:
            raise ValidationError(f"A tag is one to {TAG_MAX} characters.")


def facts_are_small(value):
    """The facts of a post: a few short labels."""
    if not isinstance(value, list) or len(value) > FACTS_MAX:
        raise ValidationError(f"{FACTS_MAX} facts at most.")
    for fact in value:
        if not isinstance(fact, str) or not fact.strip() or len(fact) > FACT_MAX:
            raise ValidationError(f"A fact is one to {FACT_MAX} characters.")


def x_handle_is_valid(value):
    if value and not re.fullmatch(r"@?[A-Za-z0-9_]{1,15}", value):
        raise ValidationError("An X handle is up to 15 letters, digits or _.")


def bluesky_handle_is_valid(value):
    if value and not re.fullmatch(r"@?([A-Za-z0-9-]+\.)+[A-Za-z]{2,}", value):
        raise ValidationError("A Bluesky handle looks like name.bsky.social or company.com.")


def ask_facts_are_small(value):
    """The facts of an ask: a few short labels."""
    if not isinstance(value, list) or len(value) > ASK_FACTS_MAX:
        raise ValidationError(f"{ASK_FACTS_MAX} facts at most.")
    for fact in value:
        if not isinstance(fact, str) or not fact.strip() or len(fact) > ASK_FACT_MAX:
            raise ValidationError(f"A fact is one to {ASK_FACT_MAX} characters.")


def not_in_the_future(value):
    """A date the editor checked something on: today or before."""
    if value and value > timezone.localdate():
        raise ValidationError("The date cannot be in the future.")


class Identity(models.Model):
    """The sign-in provider's stable id for a person (the OIDC `sub`)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="identities")
    issuer = models.URLField()
    sub = models.CharField(max_length=255)
    # Told apart from an admin a person made, who is not the setting's to take away.
    admin_by_setting = models.BooleanField(
        "admin by the setting", default=False, db_default=False,
        help_text="This sign-in made the person an admin because their email is in VOLKIT_ADMIN_EMAILS. "
                  "They stop being one when it is taken out.")

    class Meta:
        verbose_name = "sign-in identity"
        verbose_name_plural = "Sign-in identities"
        constraints = [models.UniqueConstraint(fields=["issuer", "sub"], name="uniq_identity")]

    def __str__(self):
        return f"{self.user} @ {self.issuer}"


class App(models.Model):
    """An app whose web components this dashboard shows. Its embed_url is the only script
    source a dashboard loads besides this app's own (CONTRACT.md section 5)."""

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=200)
    app_url = models.URLField(help_text="Where the Apps card and a web component's link go.")
    api_url = models.URLField(help_text="Handed to its web components as data-up.")
    embed_url = models.URLField(blank=True, help_text="Its web components file, e.g. https://crm.example/embed/crm.js")

    class Meta:
        verbose_name = "connected app"
        verbose_name_plural = "Connected apps"

    def __str__(self):
        return self.name


class NavPlace(models.Model):
    """One place in the nav bar: this dashboard, another app, an existing system."""

    label = models.CharField(max_length=60)
    url = models.CharField(max_length=500, help_text="Absolute, or a path on this dashboard app.")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "nav bar place"
        verbose_name_plural = "Nav bar places"
        ordering = ["order", "id"]

    def __str__(self):
        return self.label


class DashLayout(models.Model):
    """How one person arranged one dashboard. Only they change it."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="dash_layouts")
    dashboard = models.SlugField(max_length=64)
    layout = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "saved dashboard layout"
        verbose_name_plural = "Saved dashboard layouts"
        constraints = [models.UniqueConstraint(fields=["user", "dashboard"], name="uniq_dash_layout")]


class OnboardingState(models.Model):
    """What the signed-in person has done of VolKit's own onboarding list. The list
    itself is `dashboard/onboarding.json`; this holds the steps they ticked."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="onboarding")
    done = models.JSONField(default=list, help_text="The ids of the steps this person ticked.")
    completed_at = models.DateTimeField(
        null=True, blank=True,
        help_text="When the person finished the list. It is set once and kept.")
    ticked_at = models.JSONField(
        default=dict, db_default={}, blank=True,
        help_text="When each ticked step was ticked: step id to ISO time.")
    tour_seen_at = models.DateTimeField(
        null=True, blank=True,
        help_text="When the person finished or skipped the guided tour. Set once; the tour "
                  "does not open by itself again.")
    notifications_seen_at = models.DateTimeField(
        null=True, blank=True,
        help_text="When the person last opened the bell in the nav bar. What is newer than this "
                  "is unread. The notifications themselves are worked out, never stored.")
    all_cards_at = models.DateTimeField(
        null=True, blank=True,
        help_text="When the person asked for the whole home page in their first days. Set once.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "onboarding progress"
        verbose_name_plural = "Onboarding progress"

    def __str__(self):
        return f"onboarding for {self.user}"


class DeletionRequest(models.Model):
    """That one person asked for their account to be deleted, and is waiting.

    A superuser carries it out on /people/deletions/; the person may cancel it until then,
    which deletes the row. Deleting the account removes it with the rest. `withdraw_claims`
    is the person's own choice: whether their public LinkedTrust certificates are taken
    down before the account goes."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="deletion_request")
    requested_at = models.DateTimeField(auto_now_add=True)
    withdraw_claims = models.BooleanField(
        default=False,
        help_text="The person asked for their public certificates on LinkedTrust to be withdrawn "
                  "before the account is deleted.")

    class Meta:
        verbose_name = "deletion request"
        verbose_name_plural = "Deletion requests"
        ordering = ["requested_at", "id"]

    def __str__(self):
        return f"deletion request of {self.user}"


class VolunteerMilestone(models.Model):
    """When a person first signed in here and first took a task on: two dates, kept for the
    staff's numbers and for the person's own record.

    An unfinished claim is deleted when it is let go or runs out, and `date_joined` is the
    invite date for a person added by the staff, so neither can be read from the other rows.
    A date is written once and never changes, after a claim is released or has expired too.
    Finishes and returns are worked out from the claims and `last_login`, not stored."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="milestone")
    first_signed_in_at = models.DateTimeField(null=True, blank=True)
    first_sign_in_estimated = models.BooleanField(
        default=False,
        help_text="The date is the day the account was made, taken when this record began: "
                  "the real first sign-in was not kept.")
    first_claimed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "volunteer milestone"
        verbose_name_plural = "Volunteer milestones"

    def __str__(self):
        return f"milestones of {self.user}"


class Certificate(models.Model):
    """A certificate a volunteer can ask for, and what it takes: finish so many of
    the tasks that count toward it. The number is the admin's to change."""

    name = models.CharField(max_length=CERT_NAME_MAX, help_text="What the certificate is called.")
    slug = models.SlugField(max_length=CERT_SLUG_MAX, unique=True, help_text="Its name in addresses.")
    description = models.CharField(max_length=CERT_DESCRIPTION_MAX, blank=True,
                                   help_text="One short line on what it is for.")
    tasks_required = models.PositiveSmallIntegerField(
        default=5,
        validators=[MinValueValidator(CERT_TASKS_MIN), MaxValueValidator(CERT_TASKS_MAX)],
        help_text="How many of its tasks a volunteer finishes before they can ask for it. "
                  "Not used when the certificate has levels.")
    silver_points = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(CERT_POINTS_MIN), MaxValueValidator(CERT_POINTS_MAX)],
        help_text="Points a volunteer has in all for Silver. Set Silver, Gold and Platinum together, "
                  "each higher than the one before, or leave all three empty.")
    gold_points = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(CERT_POINTS_MIN), MaxValueValidator(CERT_POINTS_MAX)],
        help_text="Points in all for Gold.")
    platinum_points = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(CERT_POINTS_MIN), MaxValueValidator(CERT_POINTS_MAX)],
        help_text="Points in all for Platinum.")
    active = models.BooleanField(default=True, help_text="Whether it is offered at all.")
    order = models.PositiveSmallIntegerField(default=0, help_text="The order the certificates are shown in.")

    class Meta:
        verbose_name = "certificate"
        verbose_name_plural = "Certificates"
        ordering = ["order", "id"]
        constraints = [
            # Levels come all together or not at all, and climb.
            models.CheckConstraint(
                condition=(models.Q(silver_points__isnull=True, gold_points__isnull=True, platinum_points__isnull=True)
                           | (models.Q(silver_points__isnull=False, gold_points__isnull=False,
                                       platinum_points__isnull=False,
                                       silver_points__gte=CERT_POINTS_MIN, silver_points__lte=CERT_POINTS_MAX,
                                       gold_points__gt=models.F("silver_points"),
                                       platinum_points__gt=models.F("gold_points"),
                                       platinum_points__lte=CERT_POINTS_MAX))),
                name="certificate_levels_all_or_none_ascending"),
        ]

    def __str__(self):
        return self.name

    @property
    def thresholds(self):
        """[(level, points)] lowest first, or [] when the certificate has no levels."""
        if self.silver_points is None:
            return []
        return [("silver", self.silver_points), ("gold", self.gold_points),
                ("platinum", self.platinum_points)]

    def clean(self):
        super().clean()
        values = [self.silver_points, self.gold_points, self.platinum_points]
        if all(v is None for v in values):
            return
        if any(v is None for v in values):
            raise ValidationError("Set Silver, Gold and Platinum together, or leave all three empty.")
        if not self.silver_points < self.gold_points < self.platinum_points:
            raise ValidationError("Each level takes more points than the one before: Silver, then Gold, then Platinum.")

    def validate_constraints(self, exclude=None):
        """The database's check on the levels says its own name, which nobody who
        edits a certificate can read. clean() has already said the same thing in
        plain words, so when it refuses the row the check is not said again."""
        try:
            self.clean()
        except ValidationError:
            return
        super().validate_constraints(exclude)


class Task(models.Model):
    """A task a volunteer can pick up: what to do, what it takes, what it earns.

    This app's own list of what a volunteer can do next. It is not another
    system's tasks: those live where that system keeps them."""

    title = models.CharField(max_length=TITLE_MAX, help_text="What the task is.")
    description = models.TextField(max_length=DESCRIPTION_MAX, help_text="What the volunteer is to do.")
    team = models.CharField(max_length=TEAM_MAX, blank=True, help_text="The team or scope it belongs to.")
    tags = models.JSONField(default=list, validators=[tags_are_small], help_text="Short labels: what kind of work it is.")
    minutes = models.PositiveSmallIntegerField(
        default=30,
        validators=[MinValueValidator(MINUTES_MIN), MaxValueValidator(MINUTES_MAX)],
        help_text="How long it takes, in minutes.")
    capacity = models.PositiveSmallIntegerField(
        default=1, db_default=1,
        validators=[MinValueValidator(CAPACITY_MIN), MaxValueValidator(CAPACITY_MAX)],
        help_text="How many people can take it. 1: one person at a time.")
    points = models.PositiveSmallIntegerField(
        default=1, db_default=1,
        validators=[MinValueValidator(POINTS_MIN), MaxValueValidator(POINTS_MAX)],
        help_text="What finishing it is worth. Each person who finishes it is credited this many.")
    claim_days = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(CLAIM_DAYS_MIN), MaxValueValidator(CLAIM_DAYS_MAX)],
        help_text="How many days a claim of this task is held before it is free again. "
                  "Empty: the number in Points rule.")
    due_on = models.DateField(
        null=True, blank=True,
        help_text="The day it is due. Required when a task is written or changed; "
                  "a task written before deadlines has none.")
    event = models.ForeignKey(
        "Event", null=True, blank=True, on_delete=models.SET_NULL, related_name="steps",
        help_text="The event this task is a step of. Empty: it belongs to no event.")
    certificate = models.ForeignKey(
        "Certificate", null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks",
        help_text="The certificate this task counts toward. Empty: it counts toward none.")
    url = models.URLField(blank=True, validators=[https_only], help_text="Where the work is done.")
    good_first = models.BooleanField(
        default=False, db_default=False,
        help_text="A good first task: it is marked so, and a volunteer who has finished "
                  "nothing yet sees it before the other tasks.")
    order = models.PositiveSmallIntegerField(default=0, help_text="The order the tasks are offered in.")
    active = models.BooleanField(default=True, help_text="Whether it is offered at all.")
    # Empty for a task written before this was kept: the day is not made up.
    created_at = models.DateTimeField(null=True, blank=True, editable=False, help_text="When it was added.")
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self._state.adding and self.created_at is None:
            self.created_at = timezone.now()
        super().save(*args, **kwargs)

    class Meta:
        verbose_name = "task"
        verbose_name_plural = "Tasks"
        # The order the editor gives a task comes first; the newest of the rest
        # comes next, so a task that was just written is the one on offer.
        ordering = ["order", "-id"]
        constraints = [
            # An event has one step per place in its list. Tasks of no event are not held to it.
            models.UniqueConstraint(
                fields=["event", "order"], condition=models.Q(event__isnull=False),
                name="task_event_order_unique",
                violation_error_message="This event already has a step in that place."),
        ]

    def __str__(self):
        return self.title

    def clean(self):
        """The number of places cannot go below the people who hold the task.

        The admin form reaches this through the model; the API calls
        `check_capacity` itself, so the two refuse with the same words."""
        super().clean()
        if self.pk:
            try:
                check_capacity(self, self.capacity)
            except ValidationError as error:
                raise ValidationError({"capacity": error.messages})


def check_due_on(task, due_on):
    """The deadline a task is written with: one is required, and it is not in
    the past, by the server's own date. A task that is saved again with the date
    it already has is let through, so an old task can be edited."""
    if due_on is None:
        raise ValidationError("Choose a deadline.")
    if due_on < timezone.localdate():
        stored = (Task.objects.filter(pk=task.pk).values_list("due_on", flat=True).first()
                  if task is not None and task.pk else None)
        if due_on != stored:
            raise ValidationError("The deadline can't be in the past.")


def check_capacity(task, capacity):
    """Refuse a number of places that is lower than the claims the task has."""
    held = TaskClaim.objects.filter(task=task).count() if task is not None and task.pk else 0
    if capacity is not None and capacity < held:
        who = "1 person already holds" if held == 1 else f"{held} people already hold"
        raise ValidationError(f"{who} this task.")


class TaskClaim(models.Model):
    """That one person took a task on, and whether it is done.

    A task holds as many claims as its capacity says, one per person: 1 by
    default, so one person at a time. The limit is kept by the claim view, which
    locks the task while it counts; the database keeps only one claim per person
    and task. The holder's name is shown to the others when the capacity is 1.

    A claim that has been finished carries the time it was finished at. That is
    what the staff read: who did what, and when.

    A task that has a claim cannot be deleted (PROTECT): the claim is the record
    of the work, and points and certificate progress are read from it. A task
    that is no longer wanted is archived (`active=False`), never deleted."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="task_claims")
    task = models.ForeignKey(Task, on_delete=models.PROTECT, related_name="claims")
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True, default=None,
                                        help_text="When the holder marked the task as done.")
    points = models.PositiveSmallIntegerField(
        null=True, blank=True, default=None,
        help_text="What the task was worth when this was finished. Empty while it is not done.")

    class Meta:
        verbose_name = "task claim"
        verbose_name_plural = "Task claims"
        constraints = [
            models.UniqueConstraint(fields=["user", "task"], name="uniq_task_claim"),
            # Points are credited once, when the claim is finished, and never change after:
            # editing the task's points later does not touch a finished claim.
            models.CheckConstraint(
                condition=(models.Q(completed_at__isnull=True, points__isnull=True)
                           | (models.Q(completed_at__isnull=False) & models.Q(points__isnull=False))),
                name="claim_points_iff_done"),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} claimed {self.task}"


BOARD_ITEM_MAX = 200
BOARD_TITLE_MAX = 300


class PointsRule(models.Model):
    """What a finished piece of work from the board is worth. One row, pk=1.

    Edited in the admin only: no add, no delete. A board claim keeps the value this
    held when it was finished, so changing it never changes what was earned."""

    board_task_points = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(POINTS_MIN), MaxValueValidator(POINTS_MAX)],
        help_text="What finishing a task or story from the board is worth.")
    claim_days = models.PositiveSmallIntegerField(
        default=CLAIM_DAYS_DEFAULT, db_default=CLAIM_DAYS_DEFAULT,
        validators=[MinValueValidator(CLAIM_DAYS_MIN), MaxValueValidator(CLAIM_DAYS_MAX)],
        help_text="How many days a claimed task is held, if it is not finished, before it is "
                  "free again. A task of this site may carry its own number.")

    class Meta:
        verbose_name = "points rule"
        verbose_name_plural = "Points rule"
        constraints = [
            models.CheckConstraint(condition=models.Q(pk=1), name="points_rule_single_row"),
            models.CheckConstraint(
                condition=models.Q(board_task_points__gte=POINTS_MIN, board_task_points__lte=POINTS_MAX),
                name="points_rule_in_range"),
        ]

    def __str__(self):
        return "Points rule"

    @classmethod
    def current(cls):
        """What a finished board task is worth now, read without writing: the row's
        value, or the default when the row has not been made yet."""
        value = cls.objects.filter(pk=1).values_list("board_task_points", flat=True).first()
        return value if value is not None else cls._meta.get_field("board_task_points").default

    @classmethod
    def current_claim_days(cls):
        """How long a claim is held now, read without writing."""
        value = cls.objects.filter(pk=1).values_list("claim_days", flat=True).first()
        return value if value is not None else cls._meta.get_field("claim_days").default

    @classmethod
    def load(cls):
        """The one row, made with its defaults the first time it is asked for."""
        return cls.objects.get_or_create(pk=1)[0]


class ClaimRule(models.Model):
    """How many tasks one person may take on. One row, pk=1, edited in the admin only.

    Counted over this app's tasks and the board's together. A step of an event is not
    counted: it is a small share anyone may do, and it holds no place from anyone."""

    per_day = models.PositiveSmallIntegerField(
        default=1, help_text="Tasks one person may take in a day. 0: no limit.")
    per_week = models.PositiveSmallIntegerField(
        default=3, help_text="Tasks one person may take in 7 days, today included. 0: no limit.")

    class Meta:
        verbose_name = "claim limit"
        verbose_name_plural = "Claim limits"
        constraints = [models.CheckConstraint(condition=models.Q(pk=1), name="claim_rule_single_row")]

    def __str__(self):
        return "Claim limits"

    @classmethod
    def load(cls):
        """The one row, made with its defaults the first time it is asked for."""
        return cls.objects.get_or_create(pk=1)[0]


class BoardClaim(models.Model):
    """That one person took a task or story of the task board on, and whether it is done.

    The board keeps the work; this keeps only who took it, when, what it was called
    then, and what finishing it earned. `item` is the row id of the task list
    (`board:<slug>:<kind>:<ref>`). One holder per item, held by the database. A
    finished claim is the record of the work: only the account's deletion removes it."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="board_claims")
    item = models.CharField(max_length=BOARD_ITEM_MAX, help_text="board:<project>:<task|story>:<number>")
    title = models.CharField(max_length=BOARD_TITLE_MAX, help_text="What the board called it when it was taken.")
    claimed_at = models.DateTimeField(auto_now_add=True)
    done_at = models.DateTimeField(null=True, blank=True, default=None,
                                   help_text="When the board showed it closed and the holder finished it here.")
    points = models.PositiveSmallIntegerField(
        null=True, blank=True, default=None,
        help_text="What it was worth when it was finished. Empty while it is not done.")

    class Meta:
        verbose_name = "task board claim"
        verbose_name_plural = "Task board claims"
        constraints = [
            models.UniqueConstraint(fields=["item"], name="uniq_board_claim_item"),
            models.CheckConstraint(
                condition=(models.Q(done_at__isnull=True, points__isnull=True)
                           | (models.Q(done_at__isnull=False) & models.Q(points__isnull=False))),
                name="board_claim_points_iff_done"),
        ]
        indexes = [models.Index(fields=["user", "done_at"], name="board_claim_user_done")]
        ordering = ["-claimed_at"]

    def __str__(self):
        return f"{self.user} took {self.item}"


def web_link(value):
    """A link to a certificate wherever it lives: http or https, nothing else."""
    if value and not value.lower().startswith(("http://", "https://")):
        raise ValidationError("Use a link that starts with http:// or https://.")


class CertificateRequest(models.Model):
    """That one person asked for one certificate, and whether the staff issued it.

    One row per person, certificate and level (a certificate without levels has the
    one level ""). It is open until the staff issue it: the
    issue is the time and the person who did it, and the link to the certificate
    wherever it lives. Nothing is uploaded or copied here, only the link. An
    issued row is a recorded fact: it is read, never worked out again."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="certificate_requests")
    certificate = models.ForeignKey(Certificate, on_delete=models.PROTECT, related_name="requests")
    requested_at = models.DateTimeField(auto_now_add=True)
    issued_at = models.DateTimeField(null=True, blank=True, default=None)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="certificates_issued")
    link = models.URLField(max_length=CERT_LINK_MAX, blank=True, validators=[web_link],
                           help_text="Where the certificate is. Set when it is issued.")
    rejected_at = models.DateTimeField(
        null=True, blank=True, default=None,
        help_text="When the team turned the request down. Asking again clears it.")
    rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="certificates_rejected")
    reject_reason = models.CharField(
        max_length=CERT_REASON_MAX, blank=True, default="", db_default="",
        help_text="Why it was turned down. The person who asked reads it.")
    level = models.CharField(
        max_length=len(max(LEVELS, key=len)), blank=True, default="", db_default="",
        choices=[(name, LEVEL_LABELS[name]) for name in LEVELS],
        help_text="The level asked for, when the certificate has levels. Empty when it has none.")
    linkedtrust_claim_id = models.CharField(
        max_length=64, blank=True, default="", db_default="",
        help_text="The id of the public claim LinkedTrust holds for this certificate. Empty when "
                  "it was not published there.")

    class Meta:
        verbose_name = "certificate request"
        verbose_name_plural = "Certificate requests"
        constraints = [
            models.UniqueConstraint(fields=["user", "certificate", "level"], name="uniq_certificate_level_request"),
            models.CheckConstraint(
                condition=(models.Q(issued_at__isnull=True, link="")
                           | (models.Q(issued_at__isnull=False) & ~models.Q(link=""))),
                name="certificate_issued_iff_link"),
            models.CheckConstraint(
                condition=models.Q(issued_at__isnull=True) | models.Q(rejected_at__isnull=True),
                name="certificate_not_issued_and_rejected"),
        ]
        ordering = ["-requested_at"]

    def clean(self):
        if (self.issued_at is None) != (not self.link):
            raise ValidationError("An issued certificate has a link, and a link means it was issued.")

    def __str__(self):
        return f"{self.user} asked for {self.certificate}"


# "ghost:" and a Ghost id (24 characters today), with room to spare.
GHOST_ID_MAX = 64


class ShareablePost(models.Model):
    """A post a volunteer can share: who it is from, what it is about, the facts
    it holds, and where it points.

    This app's own list of what there is to amplify. A post carries the facts and
    the words are the volunteer's; nothing here is written for them to post. The
    link a volunteer shares is this app's own page for the post: the post has one,
    and it is public, because a post is made to be shared."""

    author = models.CharField(max_length=AUTHOR_MAX, help_text="Who the post is from.")
    initials = models.CharField(max_length=INITIALS_MAX, blank=True,
                                 help_text="The letters on the badge. Left empty, they are worked out from the author.")
    handle = models.CharField(max_length=HANDLE_MAX, blank=True,
                              help_text="The account's handle, if it has one.")
    summary = models.TextField(max_length=SUMMARY_MAX,
                               help_text="What the post is about: the facts, not words to post.")
    facts = models.JSONField(default=list, validators=[facts_are_small],
                             help_text="The facts it holds: short labels.")
    source_url = models.URLField(max_length=URL_MAX, blank=True, validators=[https_only],
                                  help_text="Where the post points: the case or the source. Optional.")
    active = models.BooleanField(default=True, help_text="Whether it is offered at all.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "post to share"
        verbose_name_plural = "Posts to share"
        # The newest post is the one on offer: it is what is new to share.
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.summary[:60]

    @property
    def badge(self):
        """The letters on the badge: the ones written down, or the first letter of
        each of the first three words of the author's name."""
        if self.initials.strip():
            return self.initials.strip()
        return "".join(word[0] for word in self.author.split()[:3] if word).upper()


class PostShare(models.Model):
    """That one person shared a post. It is nobody else's business.

    A share is one person's: nobody else sees it, and nobody else can take it
    away. It is kept so the card can say the post has been shared.

    The post is one of this app's own (`post`) or a post of the site's, which
    Ghost keeps (`ghost_id`, "ghost:<Ghost's id>"). Exactly one is set. Nothing of
    the Ghost post is copied here: only its id."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="post_shares")
    post = models.ForeignKey(ShareablePost, on_delete=models.CASCADE, related_name="shares",
                             null=True, blank=True)
    ghost_id = models.CharField(max_length=GHOST_ID_MAX, null=True, blank=True,
                                help_text="The Ghost post's id, as ghost:<id>, when the post is the site's.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "post share"
        verbose_name_plural = "Post shares"
        constraints = [
            models.UniqueConstraint(fields=["user", "post"], name="uniq_post_share"),
            models.UniqueConstraint(fields=["user", "ghost_id"], name="uniq_ghost_share"),
            models.CheckConstraint(
                condition=(models.Q(post__isnull=False, ghost_id__isnull=True)
                           | models.Q(post__isnull=True, ghost_id__isnull=False)),
                name="post_share_one_post"),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} shared {self.post or self.ghost_id}"


class CompanyAsk(models.Model):
    """An ask a volunteer can put to a company: who the company is, the facts,
    and the quote that is a starting point for their own words.

    This app's own list of what there is to ask for. The editor — the staff of
    this app — writes it; a volunteer reads it, puts it in their own words and
    asks. The quote here is a starting point, never words to paste."""

    company = models.CharField(max_length=COMPANY_MAX,
                               help_text="The company the ask is put to.")
    facts = models.JSONField(default=list, validators=[ask_facts_are_small],
                             help_text="The facts it holds: short labels.")
    quote = models.TextField(max_length=QUOTE_MAX,
                             help_text="The starting point for the volunteer's own words.")
    link = models.URLField(max_length=ASK_URL_MAX, blank=True, validators=[https_only],
                           help_text="Where the facts came from. Optional.")
    region = models.CharField(max_length=REGION_MAX, blank=True, default="", db_default="",
                              help_text="Where the company operates, for example a city or a country.")
    x_handle = models.CharField("X handle", max_length=16, blank=True, default="", db_default="",
                                validators=[x_handle_is_valid],
                                help_text="The company's account on X. A post to X mentions it. Optional.")
    bluesky_handle = models.CharField(max_length=254, blank=True, default="", db_default="",
                                      validators=[bluesky_handle_is_valid],
                                      help_text="The company's account on Bluesky. A post there mentions it. Optional.")
    reason = models.TextField(max_length=REASON_MAX, blank=True, default="", db_default="",
                              help_text="Why we ask this company, in your own plain words. It is "
                                        "context for the volunteer, never words to post.")
    facts_checked_on = models.DateField(null=True, blank=True, validators=[not_in_the_future],
                                        help_text="When the facts were last checked.")
    active = models.BooleanField(default=True, help_text="Whether it is offered at all.")
    order = models.PositiveSmallIntegerField(default=0,
                                             help_text="The order the asks are offered in.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "company ask"
        verbose_name_plural = "Company asks"
        # The order the editor gives an ask comes first; the newest of the rest
        # comes next, so an ask that was just written is the one on offer.
        ordering = ["order", "-id"]

    def __str__(self):
        return self.company


class CompanyAskDraft(models.Model):
    """That one person wrote the ask in their own words. It is nobody else's
    business.

    A draft is one person's: nobody else sees it, and nobody else can take it
    away. It never changes the shared ask."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="company_ask_drafts")
    ask = models.ForeignKey(CompanyAsk, on_delete=models.CASCADE, related_name="drafts")
    text = models.TextField(max_length=DRAFT_MAX,
                            help_text="The volunteer's own words for this ask.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "company ask draft"
        verbose_name_plural = "Company ask drafts"
        constraints = [models.UniqueConstraint(fields=["user", "ask"],
                                                name="uniq_company_ask_draft")]
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.user} drafted {self.ask}"


class CompanyAskShare(models.Model):
    """That one person put an ask to its company: pressed to post it, or copied
    the words. Their own history, and nobody else's business."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="company_ask_shares")
    ask = models.ForeignKey(CompanyAsk, on_delete=models.CASCADE, related_name="shares")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "company ask sent"
        verbose_name_plural = "Company asks sent"
        constraints = [models.UniqueConstraint(fields=["user", "ask"], name="uniq_company_ask_share")]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} asked {self.ask}"


class Event(models.Model):
    """An event volunteers can come to or share: what it is, when it starts, who
    speaks, and where to read more.

    This app's own list of events, and the record of them. Nothing else holds
    the events, so nothing is copied from another system. The speaker's
    fundraiser is a link the speaker's own page holds; it is shown, never
    collected. Nobody who comes is recorded here."""

    title = models.CharField(max_length=EVENT_TITLE_MAX, help_text="What the event is.")
    starts_at = models.DateTimeField(db_index=True, help_text="When it starts.")
    url = models.URLField(max_length=EVENT_URL_MAX, blank=True, validators=[https_only],
                          help_text="Where to read about the event. Optional.")
    speaker = models.CharField(max_length=EVENT_SPEAKER_MAX, blank=True,
                               help_text="Who speaks. Optional.")
    place = models.CharField(max_length=EVENT_PLACE_MAX, blank=True, default="", db_default="",
                             help_text="Where it is: an address, or the meeting's https link. Optional.")
    fundraiser_url = models.URLField(max_length=EVENT_URL_MAX, blank=True, validators=[https_only],
                                     help_text="The speaker's fundraiser or donation page. Optional.")
    active = models.BooleanField(default=True, help_text="Whether it is offered at all.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "event"
        verbose_name_plural = "Events"
        # The next one to happen comes first.
        ordering = ["starts_at", "id"]

    def __str__(self):
        return self.title
