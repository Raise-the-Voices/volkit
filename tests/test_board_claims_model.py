"""The rows of a board claim and of the points rule: one holder per item, points tied
to the finish, one rule row, the admin's limits, and the person's total."""

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db import connection
from django.utils import timezone

from dashboard import points
from dashboard.models import POINTS_MAX, POINTS_MIN, BoardClaim, PointsRule, Task, TaskClaim

ITEM = "board:volunteers:task:7"


@pytest.fixture
def ann(db):
    return get_user_model().objects.create_user(username="ann@example.com", email="ann@example.com")


@pytest.fixture
def bob(db):
    return get_user_model().objects.create_user(username="bob@example.com", email="bob@example.com")


def took(user, item=ITEM, done=False, value=3):
    return BoardClaim.objects.create(
        user=user, item=item, title="Call the clinic",
        done_at=timezone.now() if done else None, points=value if done else None)


# --- The rows. -------------------------------------------------------------

def test_one_holder_per_item(ann, bob):
    took(ann)
    with pytest.raises(IntegrityError), transaction.atomic():
        took(bob)


def test_the_same_item_cannot_be_held_twice_by_one_person(ann):
    took(ann)
    with pytest.raises(IntegrityError), transaction.atomic():
        took(ann)


def test_two_items_are_two_claims(ann):
    took(ann)
    took(ann, "board:volunteers:story:7")
    assert BoardClaim.objects.count() == 2


def test_points_are_set_exactly_when_done(ann):
    with pytest.raises(IntegrityError), transaction.atomic():
        BoardClaim.objects.create(user=ann, item=ITEM, title="t", points=2)
    with pytest.raises(IntegrityError), transaction.atomic():
        BoardClaim.objects.create(user=ann, item=ITEM, title="t", done_at=timezone.now())
    assert BoardClaim.objects.count() == 0


def test_a_done_claim_with_points_is_kept(ann):
    assert took(ann, done=True).points == 3


def test_a_claim_goes_with_the_account(ann):
    took(ann, done=True)
    ann.delete()
    assert BoardClaim.objects.count() == 0


# --- The rule. -------------------------------------------------------------

def test_the_rule_is_made_with_one_point_on_first_load(db):
    assert not PointsRule.objects.exists()
    rule = PointsRule.load()
    assert (rule.pk, rule.board_task_points) == (1, 1)
    assert PointsRule.load().pk == 1
    assert PointsRule.objects.count() == 1


def test_there_is_only_one_rule_row(db):
    PointsRule.load()
    with pytest.raises(IntegrityError), transaction.atomic():
        PointsRule.objects.create(pk=2)


@pytest.mark.parametrize("value", [POINTS_MIN - 1, POINTS_MAX + 1])
def test_the_rule_keeps_to_the_limits(db, value):
    PointsRule.load()
    with pytest.raises(IntegrityError), transaction.atomic():
        PointsRule.objects.filter(pk=1).update(board_task_points=value)


def test_the_rule_validates_in_a_form(db):
    from django.core.exceptions import ValidationError
    rule = PointsRule(pk=1, board_task_points=POINTS_MAX + 1)
    with pytest.raises(ValidationError):
        rule.full_clean()


# --- The total. ------------------------------------------------------------

def test_the_total_is_local_and_board_finishes(ann, bob):
    task = Task.objects.create(title="Local", description="d", points=5)
    TaskClaim.objects.create(user=ann, task=task, completed_at=timezone.now(), points=5)
    took(ann, done=True, value=3)
    took(ann, "board:volunteers:task:8", done=False)
    took(bob, "board:volunteers:task:9", done=True, value=40)
    assert points.total(ann) == 8
    assert points.total(bob) == 40


def test_the_total_of_nobody_is_zero(ann):
    assert points.total(ann) == 0


# --- The admin. ------------------------------------------------------------

@pytest.fixture
def admin_client(client, db):
    boss = get_user_model().objects.create_superuser(username="boss@example.com", email="boss@example.com", password="x")
    client.force_login(boss)
    return client


def test_the_admin_does_not_delete_a_finished_board_claim(admin_client, ann):
    done = took(ann, done=True)
    bulk = admin_client.post("/admin/dashboard/boardclaim/", {
        "action": "delete_selected", "_selected_action": [done.id], "post": "yes"})
    assert bulk.status_code == 403
    assert admin_client.post(f"/admin/dashboard/boardclaim/{done.id}/delete/", {"post": "yes"}).status_code == 403
    assert BoardClaim.objects.count() == 1


def test_the_admin_can_remove_an_unfinished_board_claim(admin_client, ann):
    held = took(ann)
    admin_client.post(f"/admin/dashboard/boardclaim/{held.id}/delete/", {"post": "yes"})
    assert not BoardClaim.objects.exists()


def test_the_admin_shows_points_but_does_not_take_them(admin_client, ann):
    held = took(ann)
    page = admin_client.get(f"/admin/dashboard/boardclaim/{held.id}/change/")
    assert page.status_code == 200
    assert 'name="points"' not in page.content.decode()


def test_the_admin_credits_the_rule_when_a_finish_is_set_there(admin_client, ann):
    PointsRule.objects.update_or_create(pk=1, defaults={"board_task_points": 4})
    held = took(ann)
    admin_client.post(f"/admin/dashboard/boardclaim/{held.id}/change/", {
        "user": ann.id, "item": held.item, "title": held.title,
        "done_at_0": "2026-12-01", "done_at_1": "10:00:00"})
    held.refresh_from_db()
    assert held.done_at is not None and held.points == 4


def test_the_rule_admin_has_no_add_and_no_delete(admin_client):
    assert admin_client.get("/admin/dashboard/pointsrule/").status_code == 200
    assert PointsRule.objects.count() == 1
    assert admin_client.get("/admin/dashboard/pointsrule/add/").status_code == 403
    assert admin_client.post("/admin/dashboard/pointsrule/1/delete/", {"post": "yes"}).status_code == 403
    assert PointsRule.objects.count() == 1


def test_the_rule_can_be_changed_in_the_admin(admin_client):
    PointsRule.load()
    admin_client.post("/admin/dashboard/pointsrule/1/change/", {"board_task_points": 6, "claim_days": 5})
    assert PointsRule.load().board_task_points == 6


# --- The migration. --------------------------------------------------------

@pytest.mark.django_db(transaction=True)
def test_the_migration_adds_and_removes_the_tables():
    executor = MigrationExecutor(connection)
    executor.migrate([("dashboard", "0026_certificaterequest_level")])
    assert "dashboard_boardclaim" not in connection.introspection.table_names()
    executor = MigrationExecutor(connection)
    executor.migrate([("dashboard", "0027_board_claims_points_rule")])
    tables = connection.introspection.table_names()
    assert "dashboard_boardclaim" in tables and "dashboard_pointsrule" in tables
