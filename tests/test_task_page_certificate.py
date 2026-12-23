"""What a task's page says its certificate still takes.

A certificate with levels works by points, and `tasks_required` is not read for it. The
page says so in the certificate's own terms, with the numbers the certificates card
shows, so the two cannot disagree: "1 point to Gold" on both."""

import re
from pathlib import Path

import pytest
from django.utils import timezone

from dashboard.certificates import certificates, toward
from dashboard.models import Certificate, CertificateRequest, Task, TaskClaim

ROOT = Path(__file__).resolve().parent.parent


def advocate():
    """Case Advocate as the migration leaves it: Silver 2, Gold 3, Platinum 5."""
    return Certificate.objects.get(slug="case-advocate")


def earn(person, points, certificate=None):
    task = Task.objects.create(title="Done", description="d", points=points, certificate=certificate)
    TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now(), points=points)


def line(client, task):
    html = client.get(f"/tasks/{task.id}/").content.decode()
    found = re.search(r'data-task-live="certificate">(.*?)</dd>', html, re.S)
    return found.group(1).strip() if found else None


@pytest.mark.django_db
@pytest.mark.parametrize("points,words", [
    (0, " — 2 points to Silver"),
    (1, " — 1 point to Silver"),
    (2, " — 1 point to Gold"),
    (3, " — 2 points to Platinum"),
    (4, " — 1 point to Platinum"),
    # Every level is reached: there is nothing left to count.
    (5, ""),
    (9, ""),
])
def test_a_certificate_with_levels_counts_points_to_the_next_level(client, person, points, words):
    task = Task.objects.create(title="t", description="d", certificate=advocate())
    if points:
        earn(person, points)
    client.force_login(person)
    assert line(client, task) == "Counts toward your Case Advocate certificate" + words
    assert "of 5 done" not in client.get(f"/tasks/{task.id}/").content.decode()


@pytest.mark.django_db
def test_the_page_and_the_card_say_the_same_numbers(client, person):
    """The card writes `target - progress` points to `next_level`; so does the page."""
    earn(person, 2)
    row = next(r for r in certificates(person) if r["id"] == "case-advocate")
    left = row["target"] - row["progress"]
    assert (left, row["next_level"]) == (1, "gold")
    assert toward(person, advocate()) == "1 point to Gold"


@pytest.mark.django_db
def test_points_from_any_task_count_and_only_the_reader_s(client, person, other):
    """A level is reached by points in all, whatever certificate the task named."""
    task = Task.objects.create(title="t", description="d", certificate=advocate())
    earn(other, 4)
    client.force_login(person)
    assert line(client, task).endswith("2 points to Silver")
    client.force_login(other)
    assert line(client, task).endswith("1 point to Platinum")


@pytest.mark.django_db
def test_an_issued_level_is_held_whatever_the_points_say(person):
    """Gold was issued, then the points fell: the count is toward Platinum, never Silver."""
    CertificateRequest.objects.create(user=person, certificate=advocate(), level="gold",
                                      issued_at=timezone.now(), link="https://example.org/c")
    assert toward(person, advocate()) == "5 points to Platinum"


@pytest.mark.django_db
def test_a_certificate_counted_by_its_tasks_keeps_its_count(client, person):
    certificate = Certificate.objects.create(name="Advocate", slug="advocate", tasks_required=4)
    task = Task.objects.create(title="t", description="d", certificate=certificate)
    earn(person, 1, certificate)
    client.force_login(person)
    assert line(client, task) == "Counts toward your Advocate certificate — 1 of 4 done"


def test_the_words_are_the_card_s():
    """The card's counter is written in certificates.js; the page's in certificates.py.
    If the card's words change, this says the page's must follow."""
    card = (ROOT / "dashboard/static/certificates.js").read_text()
    assert "left + (left === 1 ? ' point to ' : ' points to ') + LEVEL_NAMES[one.next_level]" in card
    assert "done + ' of ' + target + ' done'" in card
