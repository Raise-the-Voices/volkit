"""The staff see which level each request is for, and what it was earned with."""

from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext

from dashboard.models import Certificate, CertificateRequest, Task
from test_certificate_levels_request import earn, levelled

PAGE = "/certificates/requests/"


def page(client, editor):
    client.force_login(editor)
    return client.get(PAGE).content.decode()


def test_an_open_request_names_its_level(client, person, editor):
    certificate = levelled()
    earn(person, 12)
    CertificateRequest.objects.create(user=person, certificate=certificate, level="gold")
    html = page(client, editor)
    assert '<span class="creq-level">Gold</span>' in html
    assert "Storyteller" in html


def test_an_issued_request_names_its_level(client, person, editor):
    from django.utils import timezone
    certificate = levelled()
    earn(person, 5)
    CertificateRequest.objects.create(user=person, certificate=certificate, level="silver",
                                      issued_at=timezone.now(), link="https://certs.example/s", issued_by=editor)
    html = page(client, editor)
    assert '<span class="creq-level">Silver</span>' in html
    assert "https://certs.example/s" in html


def test_a_request_with_no_level_shows_none(client, person, editor):
    certificate = Certificate.objects.create(name="Plain", slug="plain", tasks_required=1)
    CertificateRequest.objects.create(user=person, certificate=certificate)
    assert "creq-level" not in page(client, editor)


def test_the_two_levels_of_one_person_are_two_rows(client, person, editor):
    certificate = levelled()
    earn(person, 12)
    for level in ("silver", "gold"):
        CertificateRequest.objects.create(user=person, certificate=certificate, level=level)
    html = page(client, editor)
    assert html.count("creq-level") == 2


def test_a_level_is_reviewed_by_the_tasks_and_points_in_all(client, person, editor):
    certificate = levelled()
    earn(person, 5)
    earn(person, 1, certificate=Certificate.objects.get(slug="storyteller"))
    CertificateRequest.objects.create(user=person, certificate=certificate, level="silver")
    html = page(client, editor)
    assert "(5 points)" in html and "(1 point)" in html
    assert "No finished task is left on record" not in html


def test_the_page_does_not_ask_again_for_each_request(client, person, other, editor):
    certificate = levelled()
    earn(person, 12)
    CertificateRequest.objects.create(user=person, certificate=certificate, level="silver")
    client.force_login(editor)
    client.get(PAGE)
    with CaptureQueriesContext(connection) as few:
        client.get(PAGE)
    earn(other, 30)
    for level in ("silver", "gold", "platinum"):
        CertificateRequest.objects.create(user=other, certificate=certificate, level=level)
    with CaptureQueriesContext(connection) as many:
        client.get(PAGE)
    assert len(many) == len(few)


def test_a_volunteer_still_cannot_open_the_page(client, person):
    client.force_login(person)
    assert client.get(PAGE).status_code == 403
