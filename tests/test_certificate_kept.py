"""An issued certificate stays its holder's, whatever becomes of the certificate it came from."""

import pytest
from django.utils import timezone

from dashboard.models import Certificate, CertificateRequest

MINE = "/api/me/certificates/"
LINK = "https://certs.example/abc"
LEVELS = {"silver_points": 5, "gold_points": 12, "platinum_points": 30}


def issued(person, level="", **over):
    certificate = Certificate.objects.create(name="Storyteller", slug="storyteller", **over)
    CertificateRequest.objects.create(user=person, certificate=certificate, level=level, link=LINK,
                                      issued_at=timezone.now())
    return certificate


def rows(client, person):
    client.force_login(person)
    return {r["id"]: r for r in client.get(MINE).json()["certificates"]}


@pytest.mark.parametrize("level, before, change, name", [
    ("", {}, {"active": False}, "Storyteller"),
    ("silver", LEVELS, {"active": False}, "Storyteller (Silver)"),
    ("", {}, LEVELS, "Storyteller"),
    ("silver", LEVELS, dict.fromkeys(LEVELS), "Storyteller (Silver)"),
], ids=["off", "level-off", "given-levels", "levels-removed"])
def test_it_stays_when_the_certificate_changes(client, person, level, before, change, name):
    certificate = issued(person, level, **before)
    assert not any(":" in key for key in rows(client, person)), "its own row shows it, once"
    Certificate.objects.filter(pk=certificate.pk).update(**change)
    got = rows(client, person)[f"storyteller:{level or 'issued'}"]
    assert (got["name"], got["state"], got["link"]) == (name, "issued", LINK) and got["issued_at"]


def test_only_what_was_issued_is_kept(client, person, other):
    certificate = issued(other)
    CertificateRequest.objects.create(user=person, certificate=certificate)
    Certificate.objects.filter(pk=certificate.pk).update(active=False)
    assert rows(client, person) == {}
    assert "storyteller:issued" in rows(client, other)
