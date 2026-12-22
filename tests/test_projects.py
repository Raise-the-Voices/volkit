"""The "Active projects" card: projects with open work, counted from the board's rows."""

from dashboard.projects import active_projects


def row(slug, name):
    return {"project_slug": slug, "project_name": name}


def test_a_project_is_counted_by_its_open_items():
    rows = [row("a", "Alpha"), row("b", "Beta"), row("b", "Beta"), row("b", "Beta")]
    assert active_projects(rows) == [
        {"slug": "b", "name": "Beta", "open": 3},
        {"slug": "a", "name": "Alpha", "open": 1},
    ]


def test_equal_counts_are_sorted_by_name():
    rows = [row("z", "zebra"), row("a", "Apple")]
    assert [p["name"] for p in active_projects(rows)] == ["Apple", "zebra"]


def test_a_row_with_no_project_is_left_out():
    assert active_projects([{"title": "x"}, row("", "")]) == []


def test_no_rows_no_projects():
    assert active_projects([]) == []


def test_the_card_is_on_the_page_and_stays_when_none(client, person, monkeypatch, settings):
    settings.VOLKIT_TASK_BOARD_URL = "https://board.example"
    settings.VOLKIT_TASK_BOARD_PROJECT = "1"
    client.force_login(person)
    monkeypatch.setattr("dashboard.views.active_projects", lambda: [{"slug": "a", "name": "Alpha", "open": 2}])
    page = client.get("/d/home/").content.decode()
    assert 'data-card="projects"' in page and "2 open items" in page
    monkeypatch.setattr("dashboard.views.active_projects", lambda: [])
    assert "No open work on the projects right now." in client.get("/d/home/").content.decode()


def test_a_list_from_a_board_that_failed_in_part_says_so(client, person, monkeypatch, settings):
    settings.VOLKIT_TASK_BOARD_URL = "https://board.example"
    settings.VOLKIT_TASK_BOARD_PROJECT = "1"
    monkeypatch.setattr("dashboard.views.active_projects", lambda: [{"slug": "a", "name": "Alpha", "open": 2}])
    monkeypatch.setattr("dashboard.views.board_down", lambda: True)
    client.force_login(person)
    assert "may be incomplete" in client.get("/d/home/").content.decode()
