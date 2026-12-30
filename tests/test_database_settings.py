"""The connection to the database: kept between requests by the running app, never by the tests."""

from django.db import connection

from config import settings as running


def test_the_app_keeps_its_connection_and_checks_it_before_use():
    """Opening one costs more than most of this app's queries. One the server closed
    meanwhile (a restart, a restore) is found by the check and opened again."""
    database = running.DATABASES["default"]
    assert 0 < database["CONN_MAX_AGE"] <= 60
    assert database["CONN_HEALTH_CHECKS"] is True


def test_the_tests_keep_no_connection():
    assert connection.settings_dict["CONN_MAX_AGE"] == 0
