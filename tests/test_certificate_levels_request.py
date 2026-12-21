"""Asking for a level: the server picks the person's highest level reached, one ask per
level, and a certificate without levels is asked for as it always was."""

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from conftest import EMBED
from dashboard.models import Certificate, CertificateRequest, Task, TaskClaim

ASK = "/api/me/certificates/{}/request/"
ISSUE = "/api/certificates/requests/{}/issue/"
LINK = "https://certs.example/abc"


def levelled(slug="storyteller", silver=5, gold=12, platinum=30, **over):
    return Certificate.objects.create(name=slug.title(), slug=slug, silver_points=silver,
                                      gold_points=gold, platinum_points=platinum, **over)


def earn(person, how_many, certificate=None):
    """`how_many` points in all: one finished task worth that much."""
    task = Task.objects.create(title=f"Task {Task.objects.count()}", description="Short.",
                               points=how_many, certificate=certificate)
    TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now(), points=how_many)


def ask(client, slug="storyteller"):
    return client.post(ASK.format(slug), {}, content_type="application/json", **EMBED)


def issue(client, request_id, link=LINK):
    return client.post(ISSUE.format(request_id), {"link": link}, content_type="application/json", **EMBED)


def levels_of(person):
    return list(CertificateRequest.objects.filter(user=person).order_by("id").values_list("level", flat=True))


def test_below_silver_there_is_nothing_to_ask_for(client, person):
    levelled()
    earn(person, 4)
    client.force_login(person)
    got = ask(client)
    assert got.status_code == 409
    assert "Silver" in got.json()["detail"]
    assert CertificateRequest.objects.count() == 0


def test_at_silver_the_ask_is_for_silver(client, person):
    levelled()
    earn(person, 5)
    client.force_login(person)
    assert ask(client).status_code == 201
    assert levels_of(person) == ["silver"]


def test_the_same_level_cannot_be_asked_twice(client, person):
    levelled()
    earn(person, 5)
    client.force_login(person)
    ask(client)
    got = ask(client)
    assert got.status_code == 409
    assert levels_of(person) == ["silver"]


def test_the_same_level_cannot_be_asked_again_once_issued(client, person, editor):
    levelled()
    earn(person, 5)
    client.force_login(person)
    ask(client)
    client.force_login(editor)
    assert issue(client, CertificateRequest.objects.get().id).status_code == 200
    client.force_login(person)
    assert ask(client).status_code == 409


def test_the_ask_is_for_the_highest_level_reached_not_the_lowest(client, person):
    levelled()
    earn(person, 12)
    client.force_login(person)
    assert ask(client).status_code == 201
    assert levels_of(person) == ["gold"]


def test_each_new_level_is_a_new_ask(client, person, editor):
    levelled()
    earn(person, 5)
    client.force_login(person)
    ask(client)
    client.force_login(editor)
    issue(client, CertificateRequest.objects.get().id)
    client.force_login(person)
    assert ask(client).status_code == 409
    earn(person, 7)
    assert ask(client).status_code == 201
    earn(person, 18)
    assert ask(client).status_code == 201
    assert levels_of(person) == ["silver", "gold", "platinum"]


def test_a_level_still_open_blocks_the_ask_for_that_level_only(client, person):
    levelled()
    earn(person, 5)
    client.force_login(person)
    ask(client)
    earn(person, 7)
    assert ask(client).status_code == 201
    assert levels_of(person) == ["silver", "gold"]


def test_the_points_are_all_the_finished_tasks_whatever_certificate_they_point_at(client, person):
    levelled()
    other = Certificate.objects.create(name="Other", slug="other", tasks_required=9)
    earn(person, 3, certificate=other)
    earn(person, 2)
    client.force_login(person)
    assert ask(client).status_code == 201
    assert levels_of(person) == ["silver"]


def test_a_task_in_hand_gives_no_points(client, person):
    levelled()
    task = Task.objects.create(title="Held", description="Short.", points=50)
    TaskClaim.objects.create(user=person, task=task)
    client.force_login(person)
    assert ask(client).status_code == 409


def test_an_archived_task_still_counts_for_the_level(client, person):
    levelled()
    earn(person, 5)
    Task.objects.update(active=False)
    client.force_login(person)
    assert ask(client).status_code == 201


def ask_level(client, level, slug="storyteller"):
    return client.post(ASK.format(slug), {"level": level}, content_type="application/json", **EMBED)


def undo_all(person):
    TaskClaim.objects.filter(user=person).update(completed_at=None, points=None)


def test_a_body_that_names_a_level_the_points_reach_asks_for_that_level(client, person):
    levelled()
    earn(person, 12)
    client.force_login(person)
    assert ask_level(client, "silver").status_code == 201
    assert levels_of(person) == ["silver"]


def test_gold_reached_without_asking_silver_both_can_be_asked_once(client, person):
    levelled()
    earn(person, 12)
    client.force_login(person)
    assert ask_level(client, "gold").status_code == 201
    assert ask_level(client, "silver").status_code == 201
    assert ask_level(client, "gold").status_code == 409
    assert ask_level(client, "silver").status_code == 409
    assert levels_of(person) == ["gold", "silver"]


def test_a_level_below_its_points_is_refused_even_if_a_lower_one_was_asked(client, person):
    levelled()
    earn(person, 5)
    client.force_login(person)
    assert ask_level(client, "silver").status_code == 201
    got = ask_level(client, "gold")
    assert got.status_code == 409
    assert "Gold" in got.json()["detail"]
    assert levels_of(person) == ["silver"]


@pytest.mark.parametrize("bad", ["bronze", "", "Silver", 3, None, ["gold"]])
def test_a_level_that_is_not_one_of_the_three_is_400(client, person, bad):
    levelled()
    earn(person, 45)
    client.force_login(person)
    assert ask_level(client, bad).status_code == 400
    assert CertificateRequest.objects.count() == 0


def test_a_body_on_a_certificate_without_levels_is_ignored(client, person):
    certificate = plain(1)
    task = Task.objects.create(title="T", description="Short.", certificate=certificate)
    TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now(), points=1)
    client.force_login(person)
    assert ask_level(client, "bronze", "plain").status_code == 201
    assert levels_of(person) == [""]


def test_an_issued_level_stays_and_cannot_be_asked_again_when_the_points_fall(client, person, editor):
    levelled()
    earn(person, 12)
    client.force_login(person)
    ask_level(client, "gold")
    client.force_login(editor)
    issue(client, CertificateRequest.objects.get().id)
    undo_all(person)
    client.force_login(person)
    assert ask_level(client, "gold").status_code == 409
    assert levels_of(person) == ["gold"]


def test_an_open_ask_stays_in_the_database_when_the_points_fall(client, person):
    levelled()
    earn(person, 12)
    client.force_login(person)
    ask_level(client, "gold")
    undo_all(person)
    assert ask_level(client, "gold").status_code == 409
    assert levels_of(person) == ["gold"]


def test_two_people_are_independent(client, person, other):
    levelled()
    earn(person, 12)
    earn(other, 5)
    client.force_login(person)
    ask(client)
    client.force_login(other)
    assert ask(client).status_code == 201
    assert levels_of(person) == ["gold"] and levels_of(other) == ["silver"]


def test_the_database_keeps_one_ask_per_person_certificate_and_level(db, person):
    certificate = levelled()
    CertificateRequest.objects.create(user=person, certificate=certificate, level="silver")
    CertificateRequest.objects.create(user=person, certificate=certificate, level="gold")
    with pytest.raises(IntegrityError), transaction.atomic():
        CertificateRequest.objects.create(user=person, certificate=certificate, level="silver")


def test_two_presses_at_once_make_one_ask(client, person, monkeypatch):
    """The other press made the row between the check and the write: 409, not a 500."""
    certificate = levelled()
    earn(person, 5)
    CertificateRequest.objects.create(user=person, certificate=certificate, level="silver")
    monkeypatch.setattr("django.db.models.query.QuerySet.exists", lambda self: False)
    client.force_login(person)
    got = ask(client)
    assert got.status_code == 409
    assert CertificateRequest.objects.filter(certificate=certificate).count() == 1


def test_the_issue_view_is_as_it_was_for_a_level(client, person, editor):
    levelled()
    earn(person, 12)
    client.force_login(person)
    ask(client)
    client.force_login(editor)
    got = issue(client, CertificateRequest.objects.get().id)
    assert got.status_code == 200 and got.json()["link"] == LINK
    assert issue(client, CertificateRequest.objects.get().id).status_code == 409


# --- A certificate without levels is as it was. -----------------------------------

def plain(required=2):
    return Certificate.objects.create(name="Plain", slug="plain", tasks_required=required)


def test_a_plain_certificate_is_asked_for_by_its_tasks_with_level_empty(client, person):
    certificate = plain()
    for n in range(2):
        task = Task.objects.create(title=f"T{n}", description="Short.", certificate=certificate)
        TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now(), points=1)
    client.force_login(person)
    assert ask(client, "plain").status_code == 201
    assert levels_of(person) == [""]
    assert ask(client, "plain").status_code == 409


def test_a_plain_certificate_ignores_points(client, person):
    plain()
    earn(person, 100)
    client.force_login(person)
    got = ask(client, "plain")
    assert got.status_code == 409
    assert "tasks" in got.json()["detail"]


def test_a_levelled_certificate_ignores_its_number_of_tasks(client, person):
    levelled(tasks_required=1)
    certificate = Certificate.objects.get(slug="storyteller")
    task = Task.objects.create(title="One", description="Short.", certificate=certificate, points=1)
    TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now(), points=1)
    client.force_login(person)
    assert ask(client).status_code == 409
