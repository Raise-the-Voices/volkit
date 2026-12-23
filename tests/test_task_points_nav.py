"""The nav bar carries a person's total points."""

from django.db import connection
from django.test.utils import CaptureQueriesContext

from conftest import EMBED
from dashboard.models import Task

LIST = "/api/tasks/"
JSON = {"content_type": "application/json", **EMBED}


def a_task(title="Write the report", **over):
    return Task.objects.create(title=title, description="It is short.", **over)


def claim(client, task):
    return client.post(LIST + f"{task.id}/claim/", {}, **JSON)


def finish(client, task):
    return client.post(LIST + f"{task.id}/complete/", {}, **JSON)


def done(client, person, task):
    client.force_login(person)
    claim(client, task)
    return finish(client, task)


# --- The nav. -----------------------------------------------------------------

def nav(client):
    return client.get("/api/nav/").json()


def test_the_nav_carries_the_total_as_a_number(client, person):
    done(client, person, a_task(points=6))
    got = nav(client)
    assert got["me"]["points"] == 6 and isinstance(got["me"]["points"], int)


def test_the_nav_says_zero_for_a_person_with_none(client, person):
    client.force_login(person)
    assert nav(client)["me"]["points"] == 0


def test_the_nav_holds_the_keys_it_always_held(client, person):
    client.force_login(person)
    assert set(nav(client)) == {"site", "places", "me", "login_url", "tools"}


def test_a_signed_out_visitor_has_no_me_and_so_no_points(client, db):
    assert nav(client)["me"] is None


def test_the_nav_asks_for_the_total_in_one_query(client, person):
    done(client, person, a_task("One", points=1))
    done(client, person, a_task("Two", points=2))
    with CaptureQueriesContext(connection) as seen:
        nav(client)
    assert len([q for q in seen if "dashboard_taskclaim" in q["sql"] and "SUM" in q["sql"]]) == 1
