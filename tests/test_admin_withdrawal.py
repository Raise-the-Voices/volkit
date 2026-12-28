"""/admin/ is another way to delete an account, so it does not skip the withdrawal: a person who
asked for their public certificates to come down is refused there, singly and from the list,
and pointed to /people/deletions/. Everyone else is deleted there as before."""

import pytest
from django.contrib.auth import get_user_model

from dashboard.models import Certificate, CertificateRequest, DeletionRequest

User = get_user_model()


@pytest.fixture
def root(client, db):
    user = User.objects.create_superuser("root", "r@example.com", "x")
    client.force_login(user)
    return user


def person(name, claim_id="", withdraw=False, ask=True):
    user = User.objects.create_user(name, f"{name}@example.com", password="x")
    if claim_id:
        cert = Certificate.objects.create(name=f"C{name}", slug=f"c{name}")
        CertificateRequest.objects.create(user=user, certificate=cert, issued_at="2026-01-03T00:00:00Z",
                                          link="https://lt.example/x", linkedtrust_claim_id=claim_id)
    if ask:
        DeletionRequest.objects.create(user=user, withdraw_claims=withdraw)
    return user


def single(client, user, post=False):
    url = f"/admin/auth/user/{user.pk}/delete/"
    return client.post(url, {"post": "yes"}) if post else client.get(url)


def from_list(client, *users):
    chosen = {"action": "delete_selected", "_selected_action": [u.pk for u in users]}
    return client.post("/admin/auth/user/", {**chosen, "post": "yes"}, follow=True)


def test_a_single_delete_is_refused_and_points_to_the_deletions_page(client, root):
    waiting = person("w", claim_id="11", withdraw=True)
    page = single(client, waiting).content.decode()
    assert "/people/deletions/" in page and "Nothing is deleted here" in page
    assert "Cannot delete user" in page and "their public certificates are to be withdrawn first" in page
    assert 'name="post"' not in page   # no button to confirm
    assert single(client, waiting, post=True).status_code == 200  # the page again, not a redirect
    assert User.objects.filter(pk=waiting.pk).exists() and DeletionRequest.objects.filter(user=waiting).exists()


def test_a_bulk_delete_is_refused_for_all_of_the_chosen(client, root):
    waiting = person("w", claim_id="11", withdraw=True)
    free = person("f", ask=False)
    from_list(client, waiting, free)
    assert User.objects.filter(pk=waiting.pk).exists() and User.objects.filter(pk=free.pk).exists()
    assert "/people/deletions/" in client.post("/admin/auth/user/", {
        "action": "delete_selected", "_selected_action": [waiting.pk, free.pk]}).content.decode()


@pytest.mark.parametrize("claim_id, withdraw", [("", True), ("11", False)])
def test_no_claims_left_or_none_to_withdraw_is_deleted_as_before(client, root, claim_id, withdraw):
    user = person("p", claim_id=claim_id, withdraw=withdraw)
    assert single(client, user, post=True).status_code == 302
    assert not User.objects.filter(pk=user.pk).exists()


def test_a_person_with_no_request_is_deleted_as_before(client, root):
    user = person("p", claim_id="11", ask=False)
    assert from_list(client, user).status_code == 200
    assert not User.objects.filter(pk=user.pk).exists()


def test_the_page_is_not_changed_for_a_person_without_a_request(client, root):
    page = single(client, person("p", ask=False)).content.decode()
    assert "/people/deletions/" not in page and "Are you sure" in page
