"""The "Helpful resources" card: the guides and links a volunteer is pointed to.

The list is `dashboard/resources.json`, this app's own words and the addresses of
places that live elsewhere. Nothing is copied from those places: a label, a short
note and a link. A file that cannot be read, or has no good item, is an empty
list, and the card is not on the page."""

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)
LIST_FILE = Path(__file__).resolve().parent / "resources.json"


def resources() -> list[dict]:
    """The items the card shows: a label, a note, and an https link, in file order."""
    try:
        spec = json.loads(LIST_FILE.read_text())
    except (OSError, ValueError):
        log.warning("the resources list %s could not be read", LIST_FILE)
        return []
    items = spec.get("items") if isinstance(spec, dict) else None
    if not isinstance(items, list):
        log.warning("the resources list %s has no items", LIST_FILE)
        return []
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        label, url = item.get("label"), item.get("url")
        if not (isinstance(label, str) and label.strip()
                and isinstance(url, str) and url.startswith("https://")):
            log.warning("a resource was left out: it needs a label and an https url")
            continue
        note = item.get("note")
        out.append({"label": label.strip(), "url": url,
                    "note": note.strip() if isinstance(note, str) else ""})
    return out
