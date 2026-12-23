"""The staff's two long lists, a page at a time: what has been done, and who asked for a certificate."""

import re
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from dashboard.models import Certificate, CertificateRequest, Task, TaskClaim

DONES = "/tasks/completions/"
REQUESTS = "/certificates/requests/"
NOW = timezone.now()


def people(count, start=0):
    return get_user_model().objects.bulk_create(
        get_user_model()(username=f"v{n:03}", first_name=f"Person{n:03}") for n in range(start, start + count))


def dones(count, start=0):
    """Finished claims, all at one moment: only the tie-break orders them."""
    task = Task.objects.create(title=f"Work {start}", description="d", capacity=500)
    return TaskClaim.objects.bulk_create(
        TaskClaim(user=user, task=task, completed_at=NOW, points=1) for user in people(count, start))


def requests(count, start=0, **fields):
    certificate, _ = Certificate.objects.get_or_create(slug="advocate", defaults={"name": "Case Advocate"})
    return CertificateRequest.objects.bulk_create(
        CertificateRequest(user=user, certificate=certificate, **fields) for user in people(count, start))


def names(html):
    return re.findall(r'class="dones-who">([^<]+)<', html)


@pytest.fixture
def read(client, editor):
    client.force_login(editor)
    return lambda path: client.get(path).content.decode()


@pytest.mark.parametrize("path, make", [(DONES, dones), (REQUESTS, requests)])
def test_the_list_comes_fifty_at_a_time_and_loses_nobody(read, path, make):
    make(120)
    pages = [read(f"{path}?page={n}") for n in (1, 2, 3)]
    assert [len(names(page)) for page in pages] == [50, 50, 20]
    assert len({name for page in pages for name in names(page)}) == 120
    for page, words in zip(pages, ("1–50 of 120", "51–100 of 120", "101–120 of 120")):
        assert words in page
        assert re.search(r'<nav class="cases-pager" aria-label="[^"]+">', page)
    first, middle, last = pages
    assert 'rel="prev"' not in first and 'href="?page=2">Next' in first
    assert 'href="?page=1">Previous' in middle and 'href="?page=3">Next' in middle
    assert 'rel="next"' not in last and 'href="?page=2">Previous' in last


@pytest.mark.parametrize("path, make", [(DONES, dones), (REQUESTS, requests)])
def test_one_page_has_no_pager(read, path, make):
    make(50)
    html = read(path)
    assert len(names(html)) == 50
    assert 'class="cases-pager"' not in html


@pytest.mark.parametrize("path, make", [(DONES, dones), (REQUESTS, requests)])
@pytest.mark.parametrize("asked, words", [("99", "51–60 of 60"), ("0", "51–60 of 60"), ("x", "1–50 of 60"),
                                          ("", "1–50 of 60"), ("%C2%B2", "1–50 of 60")])
def test_a_page_that_is_not_there_is_one_that_is(read, path, make, asked, words):
    make(60)
    assert words in read(f"{path}?page={asked}")


def test_another_parameter_of_the_address_is_kept(read):
    dones(60)
    assert 'href="?team=a+b&amp;page=2">Next' in read(DONES + "?team=a+b")


@pytest.mark.parametrize("path, make", [(DONES, dones), (REQUESTS, requests)])
def test_a_longer_page_makes_no_more_queries(read, path, make):
    read(path)
    make(5)
    with CaptureQueriesContext(connection) as few:
        read(path)
    make(60, start=5)
    with CaptureQueriesContext(connection) as many:
        assert len(names(read(path))) == 50
    assert len(few) == len(many)


def test_what_waits_comes_first_across_the_pages(read):
    # The oldest ask of all waits, behind many newer ones that are settled.
    waiting = requests(2)
    CertificateRequest.objects.filter(pk=waiting[0].pk).update(requested_at=NOW - timedelta(days=400))
    requests(55, start=2, rejected_at=NOW, reject_reason="r")
    requests(10, start=57, issued_at=NOW, link="https://c.example/1")
    first, second = read(REQUESTS), read(REQUESTS + "?page=2")
    assert names(first)[:2] == ["Person001", "Person000"]
    assert first.count("data-issue=") == 2
    assert "Issued</h2>" not in first and "Rejected</h2>" in first
    # The rest, in the same order; a page with none that wait does not say that none wait.
    assert len(names(second)) == 17
    assert second.index("Rejected</h2>") < second.index("Issued</h2>")
    assert "No request is waiting." not in second


def test_the_first_page_still_says_when_none_wait(read):
    requests(55, issued_at=NOW, link="https://c.example/1")
    assert "No request is waiting." in read(REQUESTS)


def test_the_count_of_what_waits_is_all_of_it(read, client):
    requests(60)
    waiting = [link for link in client.get("/api/nav/").json()["me"]["links"] if link["url"].endswith(REQUESTS)]
    assert "60" in str(waiting)


def test_taking_a_task_off_the_board_stays_on_its_page(read, client):
    dones(60)
    html = read(DONES + "?page=2")
    action = re.search(r'action="([^"]+)"', html).group(1)
    assert client.post(action).url == DONES + "?page=2"
    assert client.post(action.split("?")[0]).url == DONES
    assert client.post(action.split("?")[0] + "?page=//evil.example").url == DONES
