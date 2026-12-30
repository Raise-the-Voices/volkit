"""The admin's pages that name a person: they do not list every account."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from dashboard.models import BoardClaim, Certificate, CertificateRequest, Task, TaskClaim


def make(name, user):
    if name == "taskclaim":
        return TaskClaim.objects.create(user=user, task=Task.objects.create(title="t", description="d"))
    if name == "boardclaim":
        return BoardClaim.objects.create(user=user, item="board:sudan:task:4", title="t")
    certificate = Certificate.objects.first() or Certificate.objects.create(slug="c", name="C")
    return CertificateRequest.objects.create(user=user, certificate=certificate)


@pytest.mark.django_db
@pytest.mark.parametrize("name", ["taskclaim", "boardclaim", "certificaterequest"])
def test_a_record_s_page_holds_its_own_people_only(admin_client, person, name):
    """A select of every account made the page longer with each person who joined, and
    sent every address to whoever opened one record."""
    accounts = get_user_model()
    accounts.objects.bulk_create([accounts(username=f"v{n}@example.com") for n in range(30)])
    record = make(name, person)
    url = reverse(f"admin:dashboard_{name}_change", args=[record.pk])
    page = admin_client.get(url).content.decode()
    assert person.username in page
    assert "v7@example.com" not in page
    found = admin_client.get(reverse("admin:autocomplete"), {
        "term": "v7@", "app_label": "dashboard", "model_name": name, "field_name": "user"})
    assert [row["text"] for row in found.json()["results"]] == ["v7@example.com"]
