"""The people on /people/progress/: who is behind each number, and who needs a follow-up."""

import re
from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from dashboard import followup, progress
from dashboard.expiry import release_expired
from dashboard.models import DeletionRequest, Identity, Task, TaskClaim, VolunteerMilestone
from conftest import EMBED
from test_progress import finish_board, finish_local, volunteer

NOW = timezone.now()
PAGE = "/people/progress/"
# Each number on the page, and the group its link opens.
BEHIND = {"signed-in": "signed_in", "first-task": "claimed", "finished": "finished",
          "returned": "returned", "never-signed-in": "never_signed_in"}


def someone(first, claimed=None, last=None, **over):
    """A volunteer by exact moments: how long ago they first signed in, first took a task and last signed in."""
    user = volunteer(**over)
    VolunteerMilestone.objects.create(
        user=user, first_signed_in_at=NOW - first, first_claimed_at=None if claimed is None else NOW - claimed)
    user.last_login = None if last is None else NOW - last
    user.save(update_fields=["last_login"])
    return user


def days(n, **more):
    return timedelta(days=n, **more)


def listed(key):
    return list(followup.GROUPS[key].listed(NOW))


def counts():
    return {tab["group"].key: tab["count"] for tab in followup.tabs(NOW)}


def people_part(html):
    return html[html.index('id="people"'):html.index("</main>")]


def everyone():
    """At least one person in every group, and some in several."""
    finish_local(volunteer(40, claimed=True, last_login_days_ago=0))
    finish_board(volunteer(5, claimed=True, last_login_days_ago=1))
    volunteer(60, claimed=True, last_login_days_ago=50)
    volunteer(10)
    volunteer(1)
    volunteer(None)
    volunteer(None, claimed=True)


# --- Who is in a group. ---

@pytest.mark.parametrize("key,number", BEHIND.items())
def test_a_number_is_as_many_as_the_people_behind_it(db, key, number):
    everyone()
    assert len(listed(key)) == progress.numbers(NOW)[number] > 0


def test_not_started_begins_on_the_seventh_day(db):
    on_it = someone(days(followup.NOT_STARTED_DAYS))
    past = someone(days(90))
    someone(days(followup.NOT_STARTED_DAYS, seconds=-1))
    someone(days(90), claimed=days(80), last=days(0))
    assert listed("not-started") == [on_it, past]
    assert counts() == {"new": 1, "not-started": 2, "stopped": 0}


def test_a_new_person_is_to_welcome_until_not_started_could_list_them(db):
    today = someone(days(0))
    started = someone(days(6), claimed=days(5))
    last_moment = someone(days(followup.NOT_STARTED_DAYS, seconds=-1))
    someone(days(followup.NOT_STARTED_DAYS))
    volunteer(1, estimated=True)
    volunteer(1, is_staff=True)
    assert listed("new") == [today, started, last_moment]
    assert followup.to_welcome(NOW) == counts()["new"] == 3


def test_the_row_of_a_new_person_says_by_when_to_write_and_no_other_row_does(page):
    user = someone(days(1))
    by = user.milestone.first_signed_in_at + timedelta(hours=followup.WELCOME_HOURS)
    assert f"Welcome by {by:%-d %b %Y, %H:%M} UTC" in people_part(page("?group=new"))
    assert "Welcome by" not in people_part(page("?group=signed-in"))


def test_a_welcome_whose_time_has_passed_says_so(page):
    someone(days(3))
    part = people_part(page("?group=new"))
    assert "Welcome was due" in part and "Welcome by" not in part


def test_stopped_begins_on_the_twenty_first_day_without_a_sign_in(db):
    on_it = someone(days(90), claimed=days(80), last=days(followup.STOPPED_DAYS))
    past = someone(days(90), claimed=days(80), last=days(70))
    someone(days(90), claimed=days(80), last=days(followup.STOPPED_DAYS, seconds=-1))
    assert listed("stopped") == [on_it, past]
    assert counts() == {"new": 0, "not-started": 0, "stopped": 2}


def test_without_a_last_sign_in_the_first_one_stands_for_it(db):
    long_ago = someone(days(followup.STOPPED_DAYS), claimed=days(1))
    someone(days(followup.STOPPED_DAYS - 1), claimed=days(1))
    assert listed("stopped") == [long_ago]


def test_a_sign_in_takes_a_person_out_of_stopped(db):
    user = someone(days(90), claimed=days(80), last=days(70))
    assert listed("stopped") == [user]
    user.last_login = NOW
    user.save(update_fields=["last_login"])
    assert listed("stopped") == []


def test_a_first_claim_takes_a_person_out_of_not_started_and_letting_go_does_not_bring_them_back(client, db):
    let_go, ran_out = someone(days(30)), someone(days(30))
    assert set(listed("not-started")) == {let_go, ran_out}
    for user in (let_go, ran_out):
        client.force_login(user)
        task = Task.objects.create(title="Call", description="Call them")
        assert client.post(f"/api/tasks/{task.pk}/claim/", **EMBED).status_code == 200
        if user == let_go:
            client.delete(f"/api/tasks/{task.pk}/claim/", **EMBED)
    TaskClaim.objects.filter(user=ran_out).update(created_at=NOW - days(400))
    release_expired()
    assert not TaskClaim.objects.exists()
    assert listed("not-started") == []


def test_a_person_who_asked_to_be_deleted_is_not_followed_up_and_changes_no_number(db):
    waiting = [someone(days(30)), someone(days(90), claimed=days(80), last=days(70)), someone(days(1))]
    before = progress.numbers(NOW)
    assert counts() == {"new": 1, "not-started": 1, "stopped": 1}
    for user in waiting:
        DeletionRequest.objects.create(user=user)
    assert counts() == {"new": 0, "not-started": 0, "stopped": 0}
    assert listed("new") == listed("not-started") == listed("stopped") == [] and followup.to_welcome(NOW) == 0
    assert progress.numbers(NOW) == before and len(listed("signed-in")) == 3


@pytest.mark.parametrize("over", [{"is_staff": True}, {"is_superuser": True}, {"is_active": False}])
def test_staff_superusers_and_inactive_accounts_are_in_no_group(db, over):
    finish_local(someone(days(90), claimed=days(80), last=days(40), **over))
    someone(days(90), **over)
    volunteer(None, **over)
    assert [key for key in followup.GROUPS if listed(key)] == []


def test_a_person_with_an_identity_and_no_date_is_not_called_never_signed_in(db):
    Identity.objects.create(user=volunteer(None), issuer="https://lt.example", sub="x")
    assert listed("never-signed-in") == []


def test_the_newest_come_first_and_ties_are_stable(db):
    old, new = someone(days(90), last=days(1)), someone(days(50), last=days(9))
    twin = someone(days(50), last=days(9))
    assert listed("signed-in") == [twin, new, old]
    assert listed("returned") == [old, twin, new]
    first, second = volunteer(None), volunteer(None)
    type(first).objects.filter(pk=first.pk).update(date_joined=NOW + days(1))
    assert listed("never-signed-in") == [first, second]


# --- The page. ---

@pytest.fixture
def page(client, editor):
    client.force_login(editor)

    def _get(query=""):
        got = client.get(PAGE + query)
        assert got.status_code == 200
        return got.content.decode()
    return _get


def test_every_number_links_to_its_people_and_marks_the_one_shown(page):
    everyone()
    for key in BEHIND:
        html = page(f"?group={key}")
        for other in BEHIND:
            assert html.count(f'href="?group={other}#people"') == 1
        shown = re.findall(r'href="\?group=([\w-]+)#people"[^>]*aria-current="true"', html)
        assert shown == [key]
        assert f'id="people-title">{followup.GROUPS[key].title}</h2>' in html
        assert people_part(html).count('class="dones-row numbers-person"') == len(listed(key))


def test_a_number_that_is_zero_is_a_link_too_and_its_list_says_nobody(page):
    html = page("?group=finished")
    assert 'aria-label="Finished a task: 0. Show the people"' in html
    assert "Nobody is in this list yet." in html


@pytest.mark.parametrize("query", ["", "?group=", "?group=nobody", "?group=not-started"])
def test_it_opens_on_the_people_who_have_not_started(page, query):
    user = someone(days(30))
    html = page(query)
    assert 'id="people-title">Not started</h2>' in html and user.email in people_part(html)
    assert "Not started (1)" in html and "Stopped (0)" in html
    assert f"{followup.NOT_STARTED_DAYS} days ago or more" in people_part(html)


def test_stopped_says_why_and_an_empty_one_says_nobody(page):
    html = people_part(page("?group=stopped"))
    assert f"{followup.STOPPED_DAYS} days ago or more" in html
    assert "Nobody needs a follow-up here right now." in html


def test_a_row_says_the_dates_and_marks_an_estimate(page):
    user = someone(days(90), claimed=days(80), last=days(70))
    VolunteerMilestone.objects.filter(user=user).update(first_sign_in_estimated=True)
    html = people_part(page("?group=stopped"))

    def day(n):
        at = NOW - days(n)
        return f"{at.day} {at:%b %Y}"
    assert f"{user.get_full_name()}</span>" in html
    assert f'<a class="numbers-email" href="mailto:{user.email}">{user.email}</a>' in html
    assert f"Last sign-in: {day(70)}<" in html
    assert f"First sign-in: {day(90)} (estimate)<" in html
    assert f"First task: {day(80)}<" in html


def test_a_person_with_nothing_filled_in_is_said_in_words(page):
    user = someone(days(30))
    type(user).objects.filter(pk=user.pk).update(first_name="", last_name="", email="")
    html = people_part(page())
    for words in ("No name given", "No email on the account", "Last sign-in: not recorded", "First task: not recorded"):
        assert words in html, words
    assert "mailto:" not in html


def test_a_person_with_no_name_does_not_get_their_email_for_one(page):
    user = someone(days(30))
    type(user).objects.filter(pk=user.pk).update(first_name="", last_name="")
    html = people_part(page())
    assert "No name given" in html and f'numbers-email" href="mailto:{user.email}">{user.email}</a>' in html
    assert f'dones-who">{user.email}' not in html


def test_what_a_person_wrote_is_text_and_an_address_cannot_add_to_the_mail(page):
    user = someone(days(30))
    type(user).objects.filter(pk=user.pk).update(first_name="<script>x</script>", email="a?bcc=b&c@example.com")
    html = people_part(page())
    assert "<script>x" not in html and "&lt;script&gt;x" in html
    assert 'href="mailto:a%3Fbcc%3Db%26c@example.com"' in html


def test_the_added_show_when_they_were_added_and_no_other_date(page):
    volunteer(None)
    html = people_part(page("?group=never-signed-in"))
    assert "Added " in html and "sign-in:" not in html and "First task:" not in html


def test_the_pages_keep_the_group_and_come_back_to_the_list(page):
    for _ in range(51):
        someone(days(30))
    html = people_part(page("?group=signed-in"))
    assert "1–50 of 51" in html and html.count("numbers-person") == 50
    assert 'href="?group=signed-in&amp;page=2#people"' in html
    second = people_part(page("?group=signed-in&page=2"))
    assert "51–51 of 51" in second and second.count("numbers-person") == 1
    # A link to another group starts it at its first page.
    assert 'href="?group=stopped#people"' in second


def test_the_queries_do_not_grow_with_the_people(page):
    everyone()
    for key in followup.GROUPS:
        with CaptureQueriesContext(connection) as few:
            page(f"?group={key}")
        for _ in range(2):
            everyone()
        with CaptureQueriesContext(connection) as many:
            page(f"?group={key}")
        assert len(many) == len(few), key


@pytest.mark.parametrize("key", list(followup.GROUPS))
def test_a_volunteer_is_refused_every_group_and_reads_nobody(client, person, monkeypatch, key):
    everyone()
    monkeypatch.setattr(followup, "group_of", lambda *a: pytest.fail("read for a volunteer"))
    client.force_login(person)
    got = client.get(f"{PAGE}?group={key}")
    assert got.status_code == 403
    assert "Secret" not in got.content.decode() and "@example.com" not in got.content.decode()


def test_signed_out_goes_to_sign_in(client, db):
    got = client.get(f"{PAGE}?group=stopped")
    assert got.status_code == 302 and got["Location"].startswith("/auth/login/")
