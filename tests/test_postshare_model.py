"""PostShare holds a share of this app's own post or of a Ghost post, never both."""

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from dashboard.models import PostShare, ShareablePost


def post():
    return ShareablePost.objects.create(author="A", summary="s")


@pytest.mark.django_db
def test_a_share_of_a_hand_post_and_one_of_a_ghost_post_both_hold(person):
    PostShare.objects.create(user=person, post=post())
    PostShare.objects.create(user=person, ghost_id="ghost:" + "a" * 24)
    assert PostShare.objects.filter(user=person).count() == 2


@pytest.mark.django_db
def test_a_share_names_one_post_not_none_and_not_two(person):
    for fields in ({}, {"post": post(), "ghost_id": "ghost:x"}):
        with pytest.raises(IntegrityError), transaction.atomic():
            PostShare.objects.create(user=person, **fields)


@pytest.mark.django_db
def test_a_person_shares_a_ghost_post_once(person, other):
    PostShare.objects.create(user=person, ghost_id="ghost:x")
    with pytest.raises(IntegrityError), transaction.atomic():
        PostShare.objects.create(user=person, ghost_id="ghost:x")
    PostShare.objects.create(user=other, ghost_id="ghost:x")


@pytest.mark.django_db
def test_a_person_shares_a_hand_post_once(person):
    one = post()
    PostShare.objects.create(user=person, post=one)
    with pytest.raises(IntegrityError), transaction.atomic():
        PostShare.objects.create(user=person, post=one)


@pytest.mark.django_db(transaction=True)
def test_the_rows_that_exist_survive_the_migration(person):
    executor = MigrationExecutor(connection)
    executor.migrate([("dashboard", "0010_onboardingstate_completed_at")])
    old = executor.loader.project_state([("dashboard", "0010_onboardingstate_completed_at")]).apps
    Post, Share = old.get_model("dashboard", "ShareablePost"), old.get_model("dashboard", "PostShare")
    one = Post.objects.create(author="A", summary="s")
    Share.objects.create(user_id=person.pk, post_id=one.pk)
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())
    share = PostShare.objects.get()
    assert share.post_id == one.pk and share.ghost_id is None
