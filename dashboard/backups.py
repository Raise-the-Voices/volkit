"""When the nightly copy of the database was last made, for the people who run the site.

Only the names and the times of the files are read, never a copy itself, and no path is
shown. A run that fails leaves no file (deploy/backup-volkit.py), so an old time means there
is no newer copy. It says that a copy was made, not that it can be restored."""

from datetime import datetime, timedelta, timezone as tz

from django.conf import settings
from django.utils import timezone

# Beside the app's own folder: where the playbook puts them, owned by the user the app runs as.
FOLDER = settings.BASE_DIR.parent / "backups"

# A night and half a day: the copy is made some minutes later on some nights than on others.
LATE = timedelta(hours=36)


def last_backup():
    """`{"state": ..., "at": ...}`. The state is "ok", "late", "none" (the folder holds no
    nightly copy) or "unknown" (there is no folder to read, as on a developer's machine)."""
    try:
        times = [path.stat().st_mtime for path in FOLDER.iterdir()
                 if path.name.startswith("nightly-") and path.name.endswith(".dump")]
    except OSError:
        return {"state": "unknown", "at": None}
    if not times:
        return {"state": "none", "at": None}
    at = datetime.fromtimestamp(max(times), tz.utc)
    return {"state": "late" if timezone.now() - at > LATE else "ok", "at": at}
