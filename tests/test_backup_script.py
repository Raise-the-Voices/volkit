"""deploy/backup-volkit.py, run as the server runs it, with a pg_dump of the test's own."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "deploy" / "backup-volkit.py"
URL = "postgres://volkit_owner:p%40ss%21word@db.example:5432/volkit?sslmode=require"

# Writes half a copy, then what it was given, and fails when the test asks it to.
FAKE = """#!/bin/sh
for arg in "$@"; do case "$arg" in --file=*) file="${arg#--file=}";; esac; done
printf 'copy' > "$file"
printf '%s\\n' "$@" > "$SEEN.args"
printf '%s' "$PGPASSWORD" > "$SEEN.password"
exit "${FAIL:-0}"
"""


@pytest.fixture
def server(tmp_path):
    (tmp_path / "bin").mkdir()
    fake = tmp_path / "bin" / "pg_dump"
    fake.write_text(FAKE)
    fake.chmod(0o755)
    (tmp_path / "backups").mkdir()
    return tmp_path


def run(server, *args, **env):
    return subprocess.run(
        [sys.executable, SCRIPT, server / "backups", *args],
        env={
            "PATH": f"{server / 'bin'}{os.pathsep}{os.environ['PATH']}",
            "SEEN": str(server / "seen"),
            "VOLKIT_BACKUP_URL": URL,
            **env,
        },
        capture_output=True, text=True,
    )


def old_copies(server, prefix, count):
    now = time.time()
    names = []
    for day in range(1, count + 1):
        path = server / "backups" / f"{prefix}202601{day:02d}-030000.dump"
        path.write_text("old")
        os.utime(path, (now - 86400 * (count + 1 - day),) * 2)
        names.append(path.name)
    return names


def names(server):
    return {p.name for p in (server / "backups").iterdir()}


def test_the_password_is_given_to_pg_dump_and_shown_to_nobody(server):
    done = run(server, "14", "nightly-")
    assert done.returncode == 0, done.stderr
    assert (server / "seen.password").read_text() == "p@ss!word"
    args = (server / "seen.args").read_text()
    assert "--dbname=postgres://volkit_owner@db.example:5432/volkit?sslmode=require" in args
    for said in (args, done.stdout, done.stderr):
        assert "p%40ss" not in said and "p@ss" not in said


def test_a_copy_is_for_its_owner_only(server):
    run(server, "14", "nightly-")
    (copy,) = (server / "backups").iterdir()
    assert copy.name.startswith("nightly-") and copy.stat().st_mode & 0o777 == 0o600


def test_each_kind_deletes_only_its_own_old_copies(server):
    nightly = old_copies(server, "nightly-", 14)
    deploys = old_copies(server, "", 10)

    assert run(server, "14", "nightly-").returncode == 0
    left = names(server)
    assert nightly[0] not in left and set(nightly[1:]) <= left and set(deploys) <= left

    assert run(server, "10").returncode == 0
    left = names(server)
    assert deploys[0] not in left and set(deploys[1:]) <= left and set(nightly[1:]) <= left


def test_a_failed_copy_leaves_no_file_and_deletes_none(server):
    before = set(old_copies(server, "nightly-", 16))
    done = run(server, "14", "nightly-", FAIL="1")
    assert done.returncode != 0 and "no backup was made" in done.stderr
    assert names(server) == before


def test_what_a_killed_run_left_is_cleared(server):
    (server / "backups" / ".nightly-20260101-030000.dump.part").write_text("half")
    run(server, "14", "nightly-")
    assert not [name for name in names(server) if name.endswith(".part")]
