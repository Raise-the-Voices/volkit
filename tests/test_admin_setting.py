"""VOLKIT_ADMIN_EMAILS makes admins at sign-in, and takes back only what it gave."""

from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from dashboard import people
from dashboard.auth import Callback
from dashboard.models import Identity


@pytest.fixture(autouse=True)
def setting(db, settings):
    settings.VOLKIT_ADMIN_EMAILS = ["c@example.org"]


def sign_in(email="c@example.org", sub="1", verified=True):
    user, _ = Callback().get_or_create_user({"sub": sub, "email": email, "email_verified": verified})
    user_now = get_user_model().objects.get(pk=user.pk)
    assert user.is_staff == user_now.is_staff
    return user_now


def sync():
    out = StringIO()
    call_command("sync_admins", stdout=out)
    return out.getvalue().strip()


def is_staff(user):
    return get_user_model().objects.get(pk=user.pk).is_staff


def marked():
    return Identity.objects.filter(admin_by_setting=True).count()


def test_an_email_taken_out_is_no_admin_at_the_next_sign_in(settings):
    assert sign_in().is_staff
    settings.VOLKIT_ADMIN_EMAILS = []
    assert not sign_in().is_staff
    assert marked() == 0


def test_a_sign_in_without_a_verified_email_does_not_keep_it(settings):
    sign_in()
    settings.VOLKIT_ADMIN_EMAILS = []
    assert not sign_in(verified=False).is_staff


def test_a_sign_in_without_a_verified_email_changes_nothing_while_named():
    sign_in()
    assert sign_in(verified=False).is_staff and marked() == 1


def test_the_command_takes_it_away_at_once_and_says_how_many(settings):
    user = sign_in()
    assert sync() == "no longer admins: 0" and is_staff(user)
    settings.VOLKIT_ADMIN_EMAILS = ["other@example.org"]
    assert sync() == "no longer admins: 1" and not is_staff(user)
    assert sync() == "no longer admins: 0"


def test_an_email_put_back_is_an_admin_again(settings):
    sign_in()
    settings.VOLKIT_ADMIN_EMAILS = []
    sync()
    settings.VOLKIT_ADMIN_EMAILS = ["c@example.org"]
    assert sign_in().is_staff


def test_an_admin_someone_made_is_never_touched(settings):
    """Made an admin before the setting named them: at /people/ or in the Django admin,
    and the people who were staff before the mark existed."""
    people.ensure_account("c@example.org", admin=True)
    user = sign_in()
    assert marked() == 0
    settings.VOLKIT_ADMIN_EMAILS = []
    sync()
    assert is_staff(user) and sign_in().is_staff


def test_making_them_an_admin_by_hand_wins_over_the_setting(settings):
    user = sign_in()
    people.ensure_account("c@example.org", admin=True)
    assert marked() == 0
    settings.VOLKIT_ADMIN_EMAILS = []
    sync()
    assert is_staff(user) and sign_in().is_staff


def test_adding_them_as_a_volunteer_leaves_the_mark(settings):
    user = sign_in()
    people.ensure_account("c@example.org")
    settings.VOLKIT_ADMIN_EMAILS = []
    sync()
    assert not is_staff(user)


@pytest.mark.parametrize("again", [sync, sign_in])
def test_a_superuser_keeps_it(settings, again):
    user = sign_in()
    get_user_model().objects.filter(pk=user.pk).update(is_superuser=True)
    settings.VOLKIT_ADMIN_EMAILS = []
    again()
    assert is_staff(user) and marked() == 0


def test_a_new_email_at_the_provider_is_the_one_that_counts(settings):
    sign_in()
    assert not sign_in("new@example.org").is_staff
    settings.VOLKIT_ADMIN_EMAILS = ["new@example.org"]
    user = sign_in("new@example.org")
    assert user.is_staff and sync() == "no longer admins: 0"


def test_the_identity_page_shows_the_mark(client):
    sign_in()
    client.force_login(get_user_model().objects.create_superuser("root", "root@example.org", "x"))
    page = client.get(f"/admin/dashboard/identity/{Identity.objects.get().pk}/change/")
    assert page.status_code == 200 and b"admin by the setting" in page.content.lower()
    assert client.get("/admin/dashboard/identity/").status_code == 200
