"""The "Helpful resources" card: the list is a file, and a bad item is left out."""

import json

import pytest

from dashboard import resources as res


def write(tmp_path, monkeypatch, spec):
    f = tmp_path / "resources.json"
    f.write_text(spec if isinstance(spec, str) else json.dumps(spec))
    monkeypatch.setattr(res, "LIST_FILE", f)


def test_the_shipped_list_is_good():
    items = res.resources()
    assert items and all(i["url"].startswith("https://") and i["label"] for i in items)


def test_a_bad_item_is_left_out(tmp_path, monkeypatch):
    write(tmp_path, monkeypatch, {"items": [
        {"label": "Good", "url": "https://example.org/a", "note": " Read me "},
        {"label": "Plain http", "url": "http://example.org"},
        {"label": "", "url": "https://example.org/b"},
        {"label": "javascript", "url": "javascript:alert(1)"},
        "nope",
    ]})
    assert res.resources() == [{"label": "Good", "url": "https://example.org/a", "note": "Read me"}]


@pytest.mark.parametrize("spec", ["not json", "[]", {"items": "x"}, {}])
def test_an_unreadable_list_is_empty(tmp_path, monkeypatch, spec):
    write(tmp_path, monkeypatch, spec)
    assert res.resources() == []


def test_the_card_is_on_the_page_and_hides_when_empty(client, person, monkeypatch):
    client.force_login(person)
    assert 'data-card="resources"' in client.get("/d/home/").content.decode()
    monkeypatch.setattr("dashboard.views.resources", lambda: [])
    assert 'data-card="resources"' not in client.get("/d/home/").content.decode()
