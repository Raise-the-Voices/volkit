"""The staff read on the home page when the database was last copied."""

import os
import time

import pytest
from django.contrib.auth import get_user_model

from dashboard import backups


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(backups, "FOLDER", tmp_path)
    return tmp_path


def copy(folder, name, hours_ago):
    path = folder / name
    path.write_bytes(b"x")
    at = time.time() - hours_ago * 3600
    os.utime(path, (at, at))
    return at


def test_the_newest_nightly_copy_counts(folder):
    copy(folder, "nightly-20270101-031500.dump", 30)
    newest = copy(folder, "nightly-20270102-031500.dump", 6)
    got = backups.last_backup()
    assert got["state"] == "ok"
    assert got["at"].timestamp() == pytest.approx(newest, abs=1)


@pytest.mark.parametrize("hours, state", [(35, "ok"), (37, "late")])
def test_a_night_that_failed_is_late(folder, hours, state):
    copy(folder, "nightly-20270101-031500.dump", hours)
    assert backups.last_backup()["state"] == state


def test_a_deploy_s_copy_and_an_unfinished_one_do_not_count(folder):
    copy(folder, "20270102-120000.dump", 1)
    copy(folder, ".nightly-20270102-031500.dump.part", 1)
    assert backups.last_backup()["state"] == "none"


def test_a_folder_that_is_not_there_is_not_a_failed_backup(folder, monkeypatch):
    monkeypatch.setattr(backups, "FOLDER", folder / "no")
    assert backups.last_backup()["state"] == "unknown"


def home(client, person, **over):
    get_user_model().objects.filter(pk=person.pk).update(**over)
    client.force_login(person)
    return client.get("/d/home/").content.decode()


@pytest.mark.parametrize("hours, says", [(1, "Last backup: "), (60, "No backup since "), (None, "No nightly backup yet")])
def test_the_staff_read_it(client, person, folder, hours, says):
    if hours:
        copy(folder, "nightly-20270101-031500.dump", hours)
    page = home(client, person, is_staff=True)
    assert says in page
    assert str(folder) not in page and "nightly-2027" not in page


def test_the_staff_read_that_it_cannot_be_checked(client, person, folder, monkeypatch):
    monkeypatch.setattr(backups, "FOLDER", folder / "no")
    assert "Backups cannot be checked here" in home(client, person, is_staff=True)


def test_a_volunteer_reads_nothing_of_it(client, person, folder):
    copy(folder, "nightly-20270101-031500.dump", 60)
    assert "backup" not in home(client, person).lower()
