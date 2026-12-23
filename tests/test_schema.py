"""The form's rules, in the browser: the limits are the model's, and the checker
refuses what the model would refuse. The schema is checked by running it."""

import json
import subprocess
from pathlib import Path

from dashboard.models import (CAPACITY_MAX, CAPACITY_MIN, CERT_SLUG_MAX, DESCRIPTION_MAX, MINUTES_MAX, MINUTES_MIN,
                              POINTS_MAX, POINTS_MIN, TAG_MAX, TAGS_MAX, TEAM_MAX, TITLE_MAX)

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = (ROOT / "dashboard" / "static" / "next" / "schema.mjs").as_uri()

CASES = """
import { taskSchema, fieldErrors } from '%(uri)s';

const good = {
  title: 'Search for news about Khalid M.',
  description: 'His case has had no update since April.',
  team: 'Sudan team',
  tags: ['research'],
  minutes: 30,
  capacity: 1,
  points: 1,
  due_on: '2027-01-14',
  certificate: 'case-advocate',
  url: 'https://cases.example/khalid',
};

const cases = {
  good: good,
  trimmed: { ...good, title: '  Write the report  ', tags: [' research '] },
  blankTitle: { ...good, title: '   ' },
  longTitle: { ...good, title: 'x'.repeat(121) },
  blankDescription: { ...good, description: '  ' },
  longDescription: { ...good, description: 'x'.repeat(1001) },
  longTeam: { ...good, team: 'x'.repeat(61) },
  badTag: { ...good, tags: ['c++'] },
  longTag: { ...good, tags: ['x'.repeat(25)] },
  manyTags: { ...good, tags: ['a', 'b', 'c', 'd', 'e', 'f'] },
  noMinutes: { ...good, minutes: 0 },
  manyMinutes: { ...good, minutes: 481 },
  noPlaces: { ...good, capacity: 0 },
  manyPlaces: { ...good, capacity: 501 },
  halfAPlace: { ...good, capacity: 1.5 },
  notAPlace: { ...good, capacity: NaN },
  fivePlaces: { ...good, capacity: 5 },
  noPoints: { ...good, points: 0 },
  manyPoints: { ...good, points: 101 },
  halfAPoint: { ...good, points: 1.5 },
  notAPoint: { ...good, points: NaN },
  fivePoints: { ...good, points: 5 },
  noDay: { ...good, due_on: '' },
  missingDay: { ...good, due_on: undefined },
  oddDay: { ...good, due_on: '14/01/2027' },
  plainLink: { ...good, url: 'http://cases.example/khalid' },
  scriptLink: { ...good, url: 'javascript:alert(1)' },
  noLink: { ...good, url: '' },
  firstTask: { ...good, good_first: true },
  notATick: { ...good, good_first: 'yes' },
};

const out = {};
Object.keys(cases).forEach((name) => {
  const parsed = taskSchema.safeParse(cases[name]);
  if (parsed.success) {
    out[name] = { ok: true, value: parsed.data };
    return;
  }
  const messages = fieldErrors(parsed.error);
  const field = Object.keys(messages)[0];
  out[name] = { ok: false, field: field, message: messages[field] };
});
console.log(JSON.stringify(out));
"""


def run_node(script):
    """What node says."""
    result = subprocess.run(["node", "--input-type=module", "-e", script],
                            capture_output=True, text=True, cwd=ROOT)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def results():
    """What the checker does with each case."""
    return json.loads(run_node(CASES % {"uri": SCHEMA}))


def test_the_limits_are_the_models():
    got = json.loads(run_node(
        f"import {{ LIMITS }} from '{SCHEMA}';"
        "console.log(JSON.stringify(LIMITS));"))
    assert got == {
        "titleMax": TITLE_MAX,
        "descriptionMax": DESCRIPTION_MAX,
        "teamMax": TEAM_MAX,
        "tagMax": TAG_MAX,
        "tagsMax": TAGS_MAX,
        "minutesMin": MINUTES_MIN,
        "minutesMax": MINUTES_MAX,
        "capacityMin": CAPACITY_MIN,
        "capacityMax": CAPACITY_MAX,
        "pointsMin": POINTS_MIN,
        "pointsMax": POINTS_MAX,
        "certificateSlugMax": CERT_SLUG_MAX,
    }


def test_a_good_task_passes():
    got = results()["good"]
    assert got["ok"] is True
    assert got["value"]["title"] == "Search for news about Khalid M."


def test_what_is_written_is_what_is_read():
    got = results()["trimmed"]
    assert got["ok"] is True
    assert got["value"]["title"] == "Write the report"
    assert got["value"]["tags"] == ["research"]


def test_the_title_is_needed_and_held_to_its_limit():
    got = results()
    assert got["blankTitle"]["ok"] is False
    assert got["blankTitle"]["field"] == "title"
    assert got["blankTitle"]["message"] == "Say what the task is."
    assert got["longTitle"]["ok"] is False
    assert got["longTitle"]["message"] == f"At most {TITLE_MAX} characters."


def test_the_description_is_needed_and_held_to_its_limit():
    got = results()
    assert got["blankDescription"]["ok"] is False
    assert got["blankDescription"]["field"] == "description"
    assert got["longDescription"]["ok"] is False
    assert got["longDescription"]["message"] == f"At most {DESCRIPTION_MAX} characters."


def test_the_team_is_held_to_its_limit():
    got = results()
    assert got["longTeam"]["ok"] is False
    assert got["longTeam"]["field"] == "team"
    assert got["longTeam"]["message"] == f"At most {TEAM_MAX} characters."


def test_the_tags_are_a_few_short_labels():
    got = results()
    assert got["badTag"]["ok"] is False
    assert got["badTag"]["field"] == "tags"
    assert got["longTag"]["ok"] is False
    assert got["longTag"]["message"] == f"A tag is at most {TAG_MAX} characters."
    assert got["manyTags"]["ok"] is False
    assert got["manyTags"]["message"] == f"At most {TAGS_MAX} tags."


def test_the_minutes_are_held_to_the_limits():
    got = results()
    assert got["noMinutes"]["ok"] is False
    assert got["noMinutes"]["field"] == "minutes"
    assert got["noMinutes"]["message"] == f"At least {MINUTES_MIN} minute."
    assert got["manyMinutes"]["ok"] is False
    assert got["manyMinutes"]["message"] == f"At most {MINUTES_MAX} minutes."


def test_a_deadline_is_a_date_and_the_server_says_if_it_is_past():
    got = results()
    for name in ("noDay", "missingDay", "oddDay"):
        assert (got[name]["ok"], got[name]["field"], got[name]["message"]) == (False, "due_on", "Choose a deadline.")
    assert got["good"]["value"]["due_on"] == "2027-01-14"


def test_the_places_follow_the_models_limits():
    got = results()
    assert (got["noPlaces"]["field"], got["noPlaces"]["message"]) == ("capacity", f"At least {CAPACITY_MIN} person.")
    assert got["manyPlaces"]["message"] == f"At most {CAPACITY_MAX} people."
    assert got["halfAPlace"]["message"] == "Say a whole number of people."
    assert got["notAPlace"]["message"] == "Say how many people can take it."
    assert got["fivePlaces"]["ok"] is True and got["fivePlaces"]["value"]["capacity"] == 5


def test_the_points_follow_the_models_limits():
    got = results()
    assert (got["noPoints"]["field"], got["noPoints"]["message"]) == ("points", f"At least {POINTS_MIN} point.")
    assert got["manyPoints"]["message"] == f"At most {POINTS_MAX} points."
    assert got["halfAPoint"]["message"] == "Say a whole number of points."
    assert got["notAPoint"]["message"] == "Say what it is worth."
    assert got["fivePoints"]["ok"] is True and got["fivePoints"]["value"]["points"] == 5


def test_a_link_has_to_be_https():
    got = results()
    assert got["plainLink"]["ok"] is False
    assert got["plainLink"]["field"] == "url"
    assert got["scriptLink"]["ok"] is False
    assert got["scriptLink"]["message"] == "Use a link that starts with https://."


def test_a_task_without_a_link_is_fine():
    assert results()["noLink"]["ok"] is True


def test_the_form_takes_the_good_first_tick_and_only_a_tick():
    got = results()
    assert got["firstTask"]["ok"] and got["firstTask"]["value"]["good_first"] is True
    assert not got["notATick"]["ok"] and got["notATick"]["field"] == "good_first"
    assert got["good"]["ok"] and "good_first" not in got["good"]["value"]
