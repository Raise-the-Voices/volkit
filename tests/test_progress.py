"""The volunteer numbers: who is counted, and what the page shows."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from dashboard import followup, progress
from dashboard.models import BoardClaim, Identity, Task, TaskClaim, VolunteerMilestone

NOW = timezone.now()
PAGE = "/people/progress/"
_n = [0]


def volunteer(first_days_ago=None, claimed=False, last_login_days_ago=None, estimated=False, **user_over):
    """A volunteer; `first_days_ago` None means no recorded first sign-in."""
    _n[0] += 1
    user = get_user_model().objects.create_user(
        username=f"v{_n[0]}", email=f"v{_n[0]}@example.com", first_name="Vera", last_name=f"Secret{_n[0]}", **user_over)
    if first_days_ago is not None or claimed:
        first = None if first_days_ago is None else NOW - timedelta(days=first_days_ago, seconds=-5)
        VolunteerMilestone.objects.create(
            user=user, first_signed_in_at=first, first_sign_in_estimated=estimated,
            first_claimed_at=NOW if claimed else None)
    if last_login_days_ago is not None:
        user.last_login = NOW - timedelta(days=last_login_days_ago)
        user.save(update_fields=["last_login"])
    return user


def finish_local(user, undone=False):
    task = Task.objects.create(title=f"T{user.pk}")
    claim = TaskClaim.objects.create(user=user, task=task)
    if not undone:
        TaskClaim.objects.filter(pk=claim.pk).update(completed_at=NOW, points=1)
    return claim


def finish_board(user, n=1):
    BoardClaim.objects.create(user=user, item=f"board:p:task:{user.pk}-{n}", title="x", done_at=NOW, points=1)


def test_an_empty_database_counts_nothing_and_shows_no_percentage(db):
    got = progress.numbers(NOW)
    assert got["signed_in"] == 0 and got["claimed_percent"] is None
    assert got["finished_percent"] is None and got["returned_percent"] is None
    assert got["never_signed_in"] == 0


def test_signed_in_leaves_out_staff_superusers_inactive_and_people_without_a_date(db):
    volunteer(1)
    volunteer(1, is_staff=True)
    volunteer(1, is_superuser=True)
    volunteer(1, is_active=False)
    volunteer(None)
    assert progress.numbers(NOW)["signed_in"] == 1


def test_took_a_first_task_and_its_percentage(db):
    volunteer(5, claimed=True)
    volunteer(5)
    volunteer(5)
    volunteer(5, claimed=True)
    got = progress.numbers(NOW)
    assert (got["signed_in"], got["claimed"], got["claimed_percent"]) == (4, 2, 50)


def test_finished_counts_each_person_once_whichever_kind(db):
    both = volunteer(5)
    finish_local(both)
    finish_board(both)
    finish_board(both, 2)
    board_only = volunteer(5)
    finish_board(board_only)
    undone = volunteer(5)
    finish_local(undone, undone=True)
    volunteer(5)
    got = progress.numbers(NOW)
    assert (got["finished"], got["finished_percent"]) == (2, 50)


def test_a_finish_by_somebody_not_in_the_base_is_not_counted(db):
    finish_local(volunteer(None))
    finish_local(volunteer(5, is_staff=True))
    assert progress.numbers(NOW)["finished"] == 0


def test_coming_back_at_exactly_30_days_counts_and_just_under_does_not(db):
    on_the_day = volunteer(40)
    on_the_day.last_login = VolunteerMilestone.objects.get(user=on_the_day).first_signed_in_at + timedelta(days=30)
    on_the_day.save(update_fields=["last_login"])
    under = volunteer(40)
    under.last_login = VolunteerMilestone.objects.get(user=under).first_signed_in_at + timedelta(days=30, seconds=-1)
    under.save(update_fields=["last_login"])
    volunteer(40)  # never signed in again
    got = progress.numbers(NOW)
    assert (got["returned"], got["returned_of"], got["returned_percent"]) == (1, 3, 33)


def test_people_too_recent_are_not_in_the_return_denominator(db):
    volunteer(10, last_login_days_ago=0)
    got = progress.numbers(NOW)
    assert (got["signed_in"], got["returned"], got["returned_of"], got["returned_percent"]) == (1, 0, 0, None)


def test_added_never_signed_in_is_its_own_line(db):
    volunteer(None)
    volunteer(None, claimed=True)  # a claim and no date, no identity
    signed = volunteer(None)
    Identity.objects.create(user=signed, issuer="https://lt.example", sub="x")
    volunteer(None, is_staff=True)
    volunteer(None, is_active=False)
    volunteer(3)
    got = progress.numbers(NOW)
    assert got["never_signed_in"] == 2 and got["signed_in"] == 1


def test_the_estimates_are_counted(db):
    volunteer(50, estimated=True)
    volunteer(50, estimated=True)
    volunteer(50)
    assert progress.numbers(NOW)["estimated"] == 2


def test_the_queries_do_not_grow_with_the_people(db):
    for _ in range(2):
        finish_local(volunteer(40, claimed=True, last_login_days_ago=0))
    with CaptureQueriesContext(connection) as few:
        progress.numbers(NOW)
    for _ in range(6):
        finish_board(volunteer(40, claimed=True, last_login_days_ago=0))
        volunteer(None)
    with CaptureQueriesContext(connection) as many:
        progress.numbers(NOW)
    assert len(many) == len(few) and len(many) <= 2


# --- The page. ---

def test_signed_out_goes_to_sign_in(client, db):
    got = client.get(PAGE)
    assert got.status_code == 302 and got["Location"].startswith("/auth/login/")


def test_a_volunteer_is_refused_before_anything_is_counted(client, person, monkeypatch):
    monkeypatch.setattr(progress, "numbers", lambda *a: pytest.fail("counted for a volunteer"))
    client.force_login(person)
    assert client.get(PAGE).status_code == 403


def test_an_editor_reads_the_numbers_and_no_name_or_email_among_them(client, editor):
    seen = volunteer(40, claimed=True, last_login_days_ago=0, estimated=True)
    finish_local(seen)
    volunteer(None)
    client.force_login(editor)
    got = client.get(PAGE)
    assert got.status_code == 200
    html = got.content.decode()
    for words in ("Volunteer numbers", "Signed in", "Took a first task", "Finished a task",
                  "Came back after 30 days", "Added and never signed in", "1 first sign-in date is an estimate"):
        assert words in html, words
    # The people are listed under the numbers, in their own section (tests/test_followup.py).
    numbers = html[:html.index('id="people"')]
    for private in (seen.email, seen.first_name, seen.last_name, editor.email):
        assert private not in numbers, private


def test_an_empty_page_says_there_is_nobody_to_count(client, editor):
    client.force_login(editor)
    html = client.get(PAGE).content.decode()
    assert "There is nobody to count yet." in html and "%" not in html.split("</h1>")[1]


def test_the_links_are_there_for_staff_and_carry_no_count(client, editor, person):
    client.force_login(editor)
    assert 'href="/people/progress/"' in client.get("/").content.decode()
    client.force_login(person)
    assert "/people/progress/" not in client.get("/").content.decode()


# --- The number to watch: a first task finished within a week. ---

def finished_after(user, *days, board=False):
    """The user finishes one task each so many days after their first sign-in."""
    first = user.milestone.first_signed_in_at
    for n, day in enumerate(days):
        if board:
            BoardClaim.objects.create(user=user, item=f"board:p:task:w{user.pk}-{n}", title="x",
                                      done_at=first + timedelta(days=day), points=1)
        else:
            task = Task.objects.create(title=f"W{user.pk}-{n}")
            TaskClaim.objects.create(user=user, task=task, completed_at=first + timedelta(days=day), points=1)
    return user


def test_the_first_week_counts_a_first_finish_within_seven_days_of_either_kind(db):
    inside = [finished_after(volunteer(30), 7), finished_after(volunteer(30), 2, 20),
              finished_after(volunteer(30), 1, board=True)]
    finished_after(volunteer(30), 7.01)
    finished_after(volunteer(30), 8, board=True)
    volunteer(30)
    got = progress.numbers(NOW)
    assert (got["first_week"], got["first_week_of"], got["first_week_percent"]) == (3, 6, 50)
    assert set(followup.GROUPS["first-week"].listed(NOW)) == set(inside)


def test_the_first_week_is_out_of_people_who_had_a_week_and_a_real_date(db):
    finished_after(volunteer(3), 1)
    finished_after(volunteer(30, estimated=True), 1)
    finished_after(volunteer(30, is_staff=True), 1)
    got = progress.numbers(NOW)
    assert (got["first_week"], got["first_week_of"], got["first_week_percent"]) == (0, 0, None)


def test_the_page_puts_the_number_to_watch_first(client, editor):
    client.force_login(editor)
    assert "There is nobody to count yet." in client.get(PAGE).content.decode()
    finished_after(volunteer(30), 1)
    volunteer(30)
    html = client.get(PAGE).content.decode()
    assert html.index("The number to watch") < html.index("<dt>Signed in</dt>")
    assert ">50%</a>" in html and "1 of the 2 volunteers" in html
