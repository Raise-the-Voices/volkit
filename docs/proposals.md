# Proposals that need the project owner's OK

Nothing here is built. Two lists, each with the most valuable first: how the site runs (1 to 7: the
deploy, a new service), and what a volunteer meets (8 to 14: product and privacy decisions). The decisions about what is kept, for
how long and who sees it are at the end of [privacy.md](privacy.md); 8, 10 and 11 say what building three of them means.

# How the site runs

## 1. Keep a copy of the backups and of vars.yml somewhere else

**Problem.** The database copies and the settings file are only on the app server. If its disk is lost, the settings are
gone, and so is every earlier copy of the database.

**Evidence.** `deploy/ansible/playbook.yml` writes the copies to `/opt/volkit/backups`; `deploy/INSTALL.md` says they
stay on this server only. `vars.yml` is made by hand on the server and copied nowhere.

**Change.** After the nightly copy, send it, encrypted before it leaves, to storage on another provider, and delete old
ones there by age. Keep `vars.yml` in a shared password manager that two people can open. Try a restore from the remote
copy every few months.

**Risk.** A second place holds personal data: it needs encryption, a key kept by two people, and a stated number of days.
An account deleted here stays in old copies until they expire, and "Your data" should say so.

**Undo.** Stop the upload and delete the remote copies.

## 2. Let a worker serve more than one request at a time

**Problem.** When the task board is slow, pages that do not need it wait too.

**Evidence.** `deploy/ansible/templates/volkit.service.j2` starts workers that each take one request at a time. On a local
copy with a slow board, threads took the wait off the pages that do not read it.

**Change.** Add `--threads 4` to the service's `ExecStart`, and a test that it stays.

**Risk.** Low. Some more memory, and up to one database connection for each thread, kept for a minute. With
threads, gunicorn's 30 second limit no longer ends a single slow request, so every call to another system must
keep its own time limit, as they do now.

**Undo.** Remove the flag and deploy.

## 3. Make sure somebody hears when the site or the backup fails

**Problem.** One person gets the alarm, and a failed backup sends nothing.

**Evidence.** `.github/workflows/watch.yml`: GitHub emails whoever last changed the schedule, and turns the schedule off
after 60 days with no activity in the repository. Only the front page is opened. A failed backup shows only as a line to
staff on the home page (`dashboard/backups.py`).

**Change.** An outside uptime service that writes to at least two people and warns before the certificate expires; an
`OnFailure=` step on `volkit-backup.service` that tells the same people.

**Risk.** A new outside service and, for the message, one more secret. Alarms nobody reads are worse than none.

**Undo.** Remove the monitor and the unit.

## 4. Say what a failed deploy left behind

**Problem.** When a step after `migrate` fails, the message says "The version that was running is still running." The code
was put back; the database was not.

**Evidence.** The `rescue` in `deploy/ansible/playbook.yml` resets the code, the packages and the static files only.
Columns added since now have a default in the database, so the older code can write to them, but the schema is still newer.

**Change.** When migrations ran, say so in the message and name the copy that was made before them.

**Risk.** Very low: text only.

**Undo.** Revert the commit.

## 5. Do not put an older version over a newer one by accident

**Problem.** The server deploys whatever commit it is given. Running an old CI run on `main` again, or an older run that
finishes last, puts older code on a newer database. A deploy by hand can also overlap one from GitHub.

**Evidence.** `deploy/update-volkit.sh` checks only that the commit exists, and takes no lock. Tried with a stand-in
playbook: it deployed the newest commit, then one twenty commits older, both without a word. `deploy.yml` deploys the
commit of each CI run that finishes.

**Change.** The script refuses a commit that is an ancestor of the one running unless told to go back, and takes a lock
(`flock`). "Going back" in `INSTALL.md` gets the same flag.

**Risk.** An urgent way back is refused if the flag is forgotten, so the message must say the flag.

**Undo.** Revert the script; the next deploy installs it.

## 6. Let an admin remove an app or a nav place for good

**Problem.** Every deploy makes again any seeded app or place that was deleted, and gives a renamed place its seeded name.
For an app, its script comes back into what the pages may load.

**Evidence.** `deploy/ansible/playbook.yml` runs `seed_places` on each deploy; `dashboard/management/commands/seed_places.py`
creates what is missing and renames a place found by its address. The playbook's comment says existing rows are never
changed. Tried: a deleted app and place came back, and a renamed place was renamed back.

**Change.** Seed only a database that has no apps and no places.

**Risk.** A place added to `seed.json` later no longer reaches an existing server; it is added in `/admin/`.
Until then: to switch an app's script off, empty its "embed url" and keep the row.

**Undo.** Revert the command.

## 7. Test the Python version the server runs

**Problem.** CI runs Python 3.12, which installs Django 6. An older Python gets Django 5.2, and nothing tests it.

**Evidence.** `requirements.txt` pins by Python version; `.github/workflows/ci.yml` uses 3.12 only; `deploy/INSTALL.md`
allows 3.10. A part of the tests run on 3.10 with Django 5.2 passed, so nothing is known to be broken.

**Change.** Find the server's `python3 --version`. If it is below 3.12, add a CI job on that version; if not, require
3.12 in `INSTALL.md` and drop the older pins.

**Risk.** One more CI job, or an install that fails on an old server.

**Undo.** Remove the job.

# What a volunteer meets

## 8. Decide who may enter

**Problem.** There is no step between a first sign-in and being a volunteer here. For a project where some people are at
risk, the team may want one.

**Evidence.** `person_for` in `dashboard/auth.py`.

**Change.** A person the team added (at `/people/` or on the team card) goes in as today. Anybody else signs in, gets a
page that says "The team will let you in", and shows up for the editors in "To welcome", with one button. The accounts
that exist today stay in.

**Risk.** A newcomer waits for a person, so it works only if somebody looks every day. That is the same habit as
[the 48-hour welcome](team/welcome.md).

**Undo.** Remove the check; nobody loses an account.

## 9. Let a newcomer past the getting-started steps

**Problem.** The dashboard opens only when all four steps are ticked, and the fourth is "First real tasks". The tasks
are on the dashboard it holds shut. This delays the number the team watches: a first task finished within a week.

**Evidence.** `home` in `dashboard/views.py` sends the person back to `/onboarding/`; `dashboard/onboarding.json`.

**Change.** Open the dashboard from the first sign-in. The steps stay as the first card until they are ticked, which the
[newcomer's home](cards.md) already does.

**Risk.** Some people will skip the reading. Watch it in the [five sessions](team/volunteer-interviews.md) before deciding.

**Undo.** Put the redirect back.

## 10. Ask before a certificate is made public

**Problem.** The notice that a certificate will be public shows only while publishing is on. A request made before that
day can be published for a person who never saw it, and nobody can say "issue it, but not in public".

**Change.** The person chooses when they ask, the answer is kept on the request, and only a yes is published. Requests
from before count as no.

**Until then.** For a request older than the day publishing was turned on, ask the person first, or paste a link.

**Risk.** One more question on the form, and fewer public certificates.

**Undo.** Drop the column; what was published stays published.

## 11. Let a person choose the name others see

**Problem.** The name comes from the first sign-in and does not change after it, even when the person changes it at
LinkedTrust. Somebody who needs an alias has to ask an admin.

**Change.** "Name shown to others" on "Your data". Left empty, others read "another volunteer".

**Risk.** Editors must still know who is who, so they keep seeing the email.

**Undo.** Remove the field; the last name typed stays.

## 12. Put the task a person holds first

**Problem.** "Do this next" draws the task board's list above the app's own. A volunteer who took one of the app's tasks
reads first a board task they cannot take today, and their own task under it.

**Change.** The list with the task they hold goes first. For somebody who holds nothing, a task marked as good to start
with goes above the board's.

**Risk.** The order is a coordinator's call, and the board's work gets fewer first looks.

**Undo.** Revert the sort.

## 13. Write down who welcomed whom

**Problem.** "To welcome" shows who is new, and it cannot show who has been written to already. Two editors may both
write, or neither.

**Change.** "I wrote to them" on the row: who pressed it and when, deleted with the account.

**Risk.** A new fact about a person, so it goes in "Your data" and in the download.

**Undo.** Drop the table.

## 14. Two things the shared sign-in would need

**Problem.** Signing out here leaves the person signed in at LinkedTrust. And two links opened together while signed out
both end in "That sign-in did not finish".

**Change.** In the shared package `django-linkedtrust-auth`: end the LinkedTrust session on sign-out where LinkedTrust
offers a way to, and keep one waiting sign-in per tab. Here the page after Sign out now says the first and links to LinkedTrust.

**Risk.** Every app that signs in with the package is touched.

**Undo.** Pin the earlier version.
