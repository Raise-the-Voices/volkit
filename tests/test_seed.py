"""The apps and nav places a fresh deploy gets: created once, never overwritten."""

import json

from django.core.management import call_command
from django.test import override_settings

from dashboard.models import App, NavPlace


def test_seed_places_creates_once_and_never_overwrites(db, tmp_path):
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({"apps": [{"slug": "cases", "name": "Cases", "app_url": "https://cases.example/",
                                          "api_url": "https://cases.example/"}],
                                "nav": [{"label": "Tasks", "url": "https://tasks.example/"}]}))
    call_command("seed_places", str(seed))
    NavPlace.objects.filter(label="Tasks").update(url="https://changed.example/")
    call_command("seed_places", str(seed))
    assert list(NavPlace.objects.values_list("url", flat=True)) == ["https://changed.example/"]
    assert App.objects.count() == 1


def test_a_place_the_row_knows_takes_its_address_from_the_setting(db, tmp_path):
    """A seed points at the places this app is set for. The file holds the
    address of the place, and where the setting says otherwise the setting
    wins, so a development seed does not point at the live places."""
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({"nav": [{"label": "Tasks", "url": "https://tasks.example/"}]}))
    with override_settings(VOLKIT_TASK_BOARD_URL="http://127.0.0.1:8000/"):
        call_command("seed_places", str(seed))
    assert NavPlace.objects.get(label="Tasks").url == "http://127.0.0.1:8000/"


def test_a_place_the_row_does_not_know_keeps_its_address(db, tmp_path):
    """The RTV site is not a setting, so the address in the file is the one it
    keeps."""
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({"nav": [{"label": "RTV site", "url": "https://raisethevoices.org/"}]}))
    call_command("seed_places", str(seed))
    assert NavPlace.objects.get(label="RTV site").url == "https://raisethevoices.org/"


def test_a_place_whose_setting_is_not_set_keeps_its_address(db, tmp_path):
    """An unset setting means off, never an error: the place keeps the address
    the file gives it."""
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({"nav": [{"label": "Cases", "url": "https://cases.example/"}]}))
    with override_settings(VOLKIT_CASES_URL=""):
        call_command("seed_places", str(seed))
    assert NavPlace.objects.get(label="Cases").url == "https://cases.example/"


def test_a_place_renamed_by_the_seed_is_renamed_and_not_added_again(db, tmp_path):
    """A place is one place however it is called. A row an older seed wrote
    down as "Tasks" is the same row the seed now calls "Task board": it is
    renamed, and the place is not on the page twice."""
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"nav": [{"label": "Tasks", "url": "https://tasks.example/"}]}))
    call_command("seed_places", str(old))
    seed = tmp_path / "new.json"
    seed.write_text(json.dumps({"nav": [{"label": "Task board", "url": "https://tasks.example/"}]}))
    call_command("seed_places", str(seed))
    assert NavPlace.objects.count() == 1
    assert NavPlace.objects.get().label == "Task board"
    assert NavPlace.objects.get().url == "https://tasks.example/"


def test_a_row_the_admin_has_kept_is_not_renamed_by_the_seed(db, tmp_path):
    """A row is admin data after the first deploy. A place the seed names that
    sits at another address is a different place, and it is left alone."""
    NavPlace.objects.create(label="RTV site", url="https://raisethevoices.org/")
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({"nav": [{"label": "Task board", "url": "https://tasks.example/"}]}))
    call_command("seed_places", str(seed))
    assert NavPlace.objects.get(label="RTV site").url == "https://raisethevoices.org/"
    assert NavPlace.objects.filter(label="Task board").exists()
