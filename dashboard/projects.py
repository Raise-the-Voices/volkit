"""The "Active projects" card: the board's projects that have open work.

Nothing is read here and nothing is kept. The rows are the ones `board_tasks()`
already read (open tasks, and stories with no task to do), so a project is
"active" when the board says it has at least one open item, and the number is
how many. The name is the board's own. A project with no open item is not in
the list: the board lists open items only."""

from collections import Counter

from .board import board_tasks


def active_projects(rows=None) -> list[dict]:
    """The projects with open work: slug, name, and how many open items, the
    busiest first, then by name. `rows` is for a caller that has them already."""
    rows = board_tasks() if rows is None else rows
    names, counts = {}, Counter()
    for row in rows:
        slug = row.get("project_slug") or ""
        if not slug:
            continue
        names.setdefault(slug, row.get("project_name") or slug)
        counts[slug] += 1
    projects = [{"slug": slug, "name": names[slug], "open": n} for slug, n in counts.items()]
    return sorted(projects, key=lambda p: (-p["open"], p["name"].lower()))
