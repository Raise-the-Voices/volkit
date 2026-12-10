"""The form that puts a person on the team: the limits are the server's, and
the checker in the browser refuses what the server would refuse. The schema is
checked by running it."""

import json
import subprocess
from pathlib import Path

from dashboard.members import (MEMBER_EMAIL_MAX, MEMBER_NAME_MAX,
                               MEMBER_ROLE_MAX)

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = (ROOT / "dashboard" / "static" / "team" / "schema.mjs").as_uri()

CASES = """
import { memberSchema, fieldErrors } from '%(uri)s';

const good = {
  email: 'muthoni@example.org',
  name: 'Muthoni',
  role: 'UX',
};

const cases = {
  good: good,
  trimmed: { ...good, email: '  Muthoni@Example.org  ', name: ' Muthoni ', role: ' UX ' },
  noName: { email: good.email },
  noRole: { email: good.email, name: good.name },
  blankEmail: { ...good, email: '   ' },
  notAnEmail: { ...good, email: 'muthoni' },
  badEmail: { ...good, email: 'muthoni@example' },
  longEmail: { ...good, email: 'x'.repeat(250) + '@example.org' },
  longName: { ...good, name: 'x'.repeat(257) },
  longRole: { ...good, role: 'x'.repeat(201) },
};

const out = {};
Object.keys(cases).forEach((name) => {
  const parsed = memberSchema.safeParse(cases[name]);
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


def test_the_limits_are_the_servers():
    got = json.loads(run_node(
        f"import {{ LIMITS }} from '{SCHEMA}';"
        "console.log(JSON.stringify(LIMITS));"))
    assert got == {
        "emailMax": MEMBER_EMAIL_MAX,
        "nameMax": MEMBER_NAME_MAX,
        "roleMax": MEMBER_ROLE_MAX,
    }


def test_a_good_member_passes():
    got = results()["good"]
    assert got["ok"] is True
    assert got["value"]["email"] == "muthoni@example.org"


def test_what_is_written_is_what_is_read():
    got = results()["trimmed"]
    assert got["ok"] is True
    assert got["value"]["email"] == "Muthoni@Example.org"
    assert got["value"]["name"] == "Muthoni"
    assert got["value"]["role"] == "UX"


def test_the_name_and_the_role_are_not_needed():
    got = results()
    assert got["noName"]["ok"] is True
    assert got["noName"]["value"]["name"] == ""
    assert got["noRole"]["ok"] is True
    assert got["noRole"]["value"]["role"] == ""


def test_the_address_is_needed():
    got = results()
    assert got["blankEmail"]["ok"] is False
    assert got["blankEmail"]["field"] == "email"
    assert got["blankEmail"]["message"] == "An email address is needed."


def test_something_that_is_not_an_address_is_refused():
    got = results()
    assert got["notAnEmail"]["ok"] is False
    assert got["notAnEmail"]["field"] == "email"
    assert got["notAnEmail"]["message"] == "That is not an email address."
    assert got["badEmail"]["ok"] is False
    assert got["badEmail"]["message"] == "That is not an email address."


def test_the_three_fields_are_held_to_their_limits():
    got = results()
    assert got["longEmail"]["ok"] is False
    assert got["longEmail"]["message"] == f"At most {MEMBER_EMAIL_MAX} characters."
    assert got["longName"]["ok"] is False
    assert got["longName"]["field"] == "name"
    assert got["longName"]["message"] == f"At most {MEMBER_NAME_MAX} characters."
    assert got["longRole"]["ok"] is False
    assert got["longRole"]["field"] == "role"
    assert got["longRole"]["message"] == f"At most {MEMBER_ROLE_MAX} characters."
