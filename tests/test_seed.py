"""The apps and nav places a fresh deploy gets: created once, never overwritten."""

import json

from django.core.management import call_command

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
