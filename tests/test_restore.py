"""The way back in deploy/INSTALL.md: the database is put back from a copy, by the document's own commands.

Needs Postgres and its client tools, so it runs with `-m concurrency`, in a database of its own."""

import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest
from django.db import connection

ROOT = Path(__file__).resolve().parents[1]
GUIDE = (ROOT / "deploy" / "INSTALL.md").read_text()
DROP = re.search(r"<<'SQL'\n(.*?)\nSQL\n", GUIDE, re.S).group(1)
PSQL = re.search(r'^psql "\$VOLKIT_BACKUP_URL" (.*?) -f ', GUIDE, re.M).group(1).split()

pytestmark = [pytest.mark.concurrency, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def run():
    """Run a client tool on a new database, as the document does."""
    if connection.vendor != "postgresql" or not shutil.which("pg_dump"):
        pytest.skip("needs Postgres and its client tools")
    at = connection.settings_dict
    name = f"restore_{uuid.uuid4().hex[:8]}"
    env = {**os.environ, "PGHOST": at["HOST"] or "", "PGPORT": str(at["PORT"] or 5432), "PGUSER": at["USER"],
           "PGPASSWORD": at["PASSWORD"], "PGDATABASE": name}

    def _run(*command, check=True):
        return subprocess.run(command, env=env, check=check, capture_output=True, text=True)

    with connection.cursor() as cursor:
        cursor.execute(f'CREATE DATABASE "{name}"')
    yield _run
    with connection.cursor() as cursor:
        cursor.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


def people(run):
    return run("psql", "-Atc", "SELECT string_agg(name, ',' ORDER BY id) FROM person").stdout.strip()


def restore(run, tmp_path, load):
    (tmp_path / "drop.sql").write_text(DROP)
    (tmp_path / "load.sql").write_text(load)
    return run("psql", *PSQL, "-f", str(tmp_path / "drop.sql"), "-f", str(tmp_path / "load.sql"), check=False)


def test_a_copy_is_put_back_whole_over_newer_tables_and_a_failure_changes_nothing(run, tmp_path):
    copy = str(tmp_path / "copy.dump")
    run("psql", "-c", "CREATE TABLE person (id serial PRIMARY KEY, name text); INSERT INTO person(name) VALUES ('before')")
    run("pg_dump", "--format=custom", f"--file={copy}")
    # What a newer version did since: a row, and a table that points at the older one.
    run("psql", "-c", "INSERT INTO person(name) VALUES ('after'); CREATE TABLE newer (person int REFERENCES person)")
    run("pg_restore", "--no-owner", "-f", str(tmp_path / "copy.sql"), copy)
    load = (tmp_path / "copy.sql").read_text()

    assert restore(run, tmp_path, load + "\nSELECT 1/0;\n").returncode
    assert people(run) == "before,after"

    done = restore(run, tmp_path, load)
    assert done.returncode == 0, done.stderr
    assert people(run) == "before"
    assert run("psql", "-Atc", "SELECT to_regclass('newer') IS NULL").stdout.strip() == "t"
