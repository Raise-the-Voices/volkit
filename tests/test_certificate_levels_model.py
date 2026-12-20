"""A certificate has no levels, or Silver, Gold and Platinum, each higher than the one
before. The numbers are the admin's; the model and the database both hold the rule."""

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from dashboard.models import CERT_POINTS_MAX, CERT_POINTS_MIN, LEVELS, Certificate


def make(**over):
    values = {"name": "Storyteller", "slug": "storyteller"}
    values.update(over)
    return Certificate(**values)


def test_the_levels_are_named_in_code_lowest_first():
    assert LEVELS == ("silver", "gold", "platinum")


def test_a_certificate_with_no_levels_is_valid_and_has_no_thresholds(db):
    certificate = make()
    certificate.full_clean()
    assert certificate.thresholds == []


def test_three_ascending_levels_are_valid(db):
    certificate = make(silver_points=10, gold_points=25, platinum_points=60)
    certificate.full_clean()
    assert certificate.thresholds == [("silver", 10), ("gold", 25), ("platinum", 60)]


@pytest.mark.parametrize("values", [
    {"silver_points": 10},
    {"silver_points": 10, "gold_points": 25},
    {"gold_points": 25, "platinum_points": 60},
    {"platinum_points": 60},
])
def test_a_partial_set_is_refused(db, values):
    with pytest.raises(ValidationError) as error:
        make(**values).full_clean()
    assert "together" in " ".join(error.value.messages)


@pytest.mark.parametrize("values", [
    (10, 10, 20), (10, 20, 20), (30, 20, 40), (10, 40, 30), (30, 20, 10),
])
def test_levels_that_do_not_climb_are_refused(db, values):
    silver, gold, platinum = values
    with pytest.raises(ValidationError) as error:
        make(silver_points=silver, gold_points=gold, platinum_points=platinum).full_clean()
    assert "more points" in " ".join(error.value.messages)


def test_a_level_below_the_minimum_is_refused(db):
    with pytest.raises(ValidationError) as error:
        make(silver_points=CERT_POINTS_MIN - 1, gold_points=5, platinum_points=9).full_clean()
    assert "silver_points" in error.value.message_dict


def test_a_level_above_the_maximum_is_refused(db):
    with pytest.raises(ValidationError) as error:
        make(silver_points=1, gold_points=2, platinum_points=CERT_POINTS_MAX + 1).full_clean()
    assert "platinum_points" in error.value.message_dict


def test_the_top_of_the_range_is_valid(db):
    make(silver_points=CERT_POINTS_MAX - 2, gold_points=CERT_POINTS_MAX - 1,
         platinum_points=CERT_POINTS_MAX).full_clean()


@pytest.mark.parametrize("values", [
    {"silver_points": 10},
    {"gold_points": 25, "platinum_points": 60},
    {"silver_points": 10, "gold_points": 10, "platinum_points": 20},
    {"silver_points": 30, "gold_points": 20, "platinum_points": 40},
    {"silver_points": 0, "gold_points": 5, "platinum_points": 9},
    {"silver_points": 1, "gold_points": 2, "platinum_points": CERT_POINTS_MAX + 1},
])
def test_the_database_refuses_what_the_model_refuses(db, values):
    with pytest.raises(IntegrityError), transaction.atomic():
        Certificate.objects.create(name="X", slug="x", **values)


def test_the_database_accepts_none_or_all_three(db):
    before = Certificate.objects.count()
    Certificate.objects.create(name="A", slug="a")
    Certificate.objects.create(name="B", slug="b", silver_points=1, gold_points=2, platinum_points=3)
    assert Certificate.objects.count() == before + 2


# --- The admin. -----------------------------------------------------------------

@pytest.fixture
def boss(db):
    return get_user_model().objects.create_superuser(username="r@example.com", email="r@example.com", password="x")


def form(**over):
    values = {"name": "Storyteller", "slug": "storyteller", "description": "", "tasks_required": 5,
              "silver_points": "", "gold_points": "", "platinum_points": "", "active": "on", "order": 0}
    values.update(over)
    return values


def test_the_admin_makes_a_certificate_with_levels(client, boss):
    client.force_login(boss)
    got = client.post("/admin/dashboard/certificate/add/",
                      form(silver_points=10, gold_points=25, platinum_points=60))
    assert got.status_code == 302
    assert Certificate.objects.get(slug="storyteller").thresholds == [("silver", 10), ("gold", 25), ("platinum", 60)]


def test_the_admin_makes_a_certificate_without_levels(client, boss):
    client.force_login(boss)
    assert client.post("/admin/dashboard/certificate/add/", form()).status_code == 302
    assert Certificate.objects.get(slug="storyteller").thresholds == []


@pytest.mark.parametrize("values,words", [
    ({"silver_points": 10}, "together"),
    ({"silver_points": 10, "gold_points": 5, "platinum_points": 9}, "more points"),
    ({"silver_points": 0, "gold_points": 5, "platinum_points": 9}, "greater than or equal to 1"),
    ({"silver_points": 1, "gold_points": 2, "platinum_points": CERT_POINTS_MAX + 1}, "less than or equal to"),
])
def test_the_admin_says_what_is_wrong(client, boss, values, words):
    client.force_login(boss)
    got = client.post("/admin/dashboard/certificate/add/", form(**values))
    assert got.status_code == 200
    assert words in got.content.decode()
    assert Certificate.objects.filter(slug="storyteller").count() == 0


def test_the_admin_says_the_tasks_are_not_used_with_levels(client, boss):
    client.force_login(boss)
    page = client.get("/admin/dashboard/certificate/add/").content.decode()
    assert "Not used when the certificate has levels" in page
