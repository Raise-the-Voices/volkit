#!/usr/bin/env python3
"""Copy VolKit's database to a file: volkit-backup <folder> <keep> [prefix]

The playbook installs this at /usr/local/sbin/volkit-backup. The deploy runs it before a
migration (<date>.dump) and volkit-backup.timer runs it every night (nightly-<date>.dump).
Each kind deletes only its own old copies: the newest <keep> stay.

The database's address is read from VOLKIT_BACKUP_URL. It holds the password, so it is
never an argument: every user of the server can read a command's arguments with ps.
"""

import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote


def without_password(url):
    """The address with no password in it, and the password. pg_dump takes an address only
    as an argument (PGDATABASE is a name, never an address), and a password from PGPASSWORD."""
    scheme, _, rest = url.partition("://")
    slash = rest.find("/") if "/" in rest else len(rest)
    login, at, host = rest[:slash].rpartition("@")
    user, _, password = login.partition(":")
    return f"{scheme}://{user}{at}{host}{rest[slash:]}", unquote(password)


def main(folder, keep, prefix=""):
    os.umask(0o077)  # the copy holds everything the database does
    folder, keep = Path(folder), int(keep)
    if keep < 1:
        sys.exit("keep at least one copy")
    url, password = without_password(os.environ["VOLKIT_BACKUP_URL"])
    env = {k: v for k, v in os.environ.items() if k != "VOLKIT_BACKUP_URL"}
    env.setdefault("PGCONNECT_TIMEOUT", "30")
    if password:
        env["PGPASSWORD"] = password

    # A copy has its name only once it is whole. A run that was killed can leave a part.
    for part in folder.glob(f".{prefix}[0-9]*.part"):
        part.unlink()
    name = f"{prefix}{time.strftime('%Y%m%d-%H%M%S')}.dump"
    part = folder / f".{name}.part"
    try:
        subprocess.run(
            ["pg_dump", "--format=custom", "--no-password", f"--file={part}", f"--dbname={url}"],
            env=env, check=True,
        )
        part.replace(folder / name)
    except (OSError, subprocess.CalledProcessError) as error:
        part.unlink(missing_ok=True)
        # The old copies are not touched: they may be all there is.
        reason = f"pg_dump ended with {error.returncode}" if hasattr(error, "returncode") else error
        sys.exit(f"no backup was made: {reason}")

    # The date starts with a digit, so the copies with no prefix do not match "nightly-".
    copies = sorted(folder.glob(f"{prefix}[0-9]*.dump"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in copies[keep:]:
        old.unlink()
    print(f"backup made: {folder / name}")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    main(*sys.argv[1:])
