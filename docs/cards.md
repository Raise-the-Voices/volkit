# The cards and the pages

What each one does and the rules that hold there. The rules for the whole app are in
[CLAUDE.md](../CLAUDE.md); the addresses and the settings are in [reference.md](reference.md).

## The "Your team" card

A card of the grid: the team the person is on, and — for an editor — the way to put
someone on it.

The board holds the membership, and this app keeps no copy: the card asks the board for
the roster and paints what it answers with. A write is `POST /api/members/`, for editors
(`is_staff`), and it does two things in order. The board write comes first: the board is
asked to write the membership, and only then is the account made here
(`dashboard.people.ensure_account`), the same way the **Add people** page makes one. So a
person put on the team can sign in here as well, and there is one way to make an account,
not two. The card says both things, and says it when the account could not be made: an add
that did not finish is not a quiet success.

The card adds volunteers only. The role is not the editor's to choose: every person added
from the card gets the role in `VOLKIT_TASK_BOARD_ROLE`, and a role or any other field in the
request body is ignored. This app never sends the board a blank role, because the board gives
a blank role the project's admin role. With `VOLKIT_TASK_BOARD_ROLE` unset, the board URL or
the secret unset, the write answers 503 and the card does not offer **Add a member**. The
**Add people** page (`/people/`) is the place in the UI that makes an admin, and only for a
superuser: other staff have no checkbox there, and a post that asks for it answers 403 before
anyone is added. A superuser can also set it on an account in the Django admin. A person
who signs in with no role is a volunteer, and admins are named by the developer.

No CRM user is made from the card. The CRM is added from the **Add people** page, which
is the place that knows about all three. Beside **Add a member** the card shows an **Add people**
link to `/people/` on VolKit's own origin (`data-up`), only when `can_edit` is true; the page
still answers 403 to anyone who is not staff.

The **Add people** page has a "Back to the dashboard" link at the top. Under each person whose
VolKit step succeeded it shows a read-only message to copy: the site's name, the start link and
the exact email to sign in with. It says nothing of the CRM or the board, and no email is sent.
The lede and every message say to sign in with that exact email: another email makes a separate
account that does not see the person's team or tasks. A person whose VolKit step failed gets no
message.

The roster is found by the person's own email address, and only when the sign-in said the
email is verified. It is held for five minutes for each reader. An add from the card lets go of
the added person's and the editor's own, so the editor still sees the new teammate after a reload;
an add from the **Add people** page lets go of the added person's. Everybody else on the team may
wait up to five minutes to see them. A board that does not answer is left alone for 30 seconds, for everybody:
who has a roster held still sees it, and the card says to the others that the board cannot be read.

The **Add a member** button is the control the person presses, and the page changes under
their finger when they do. Two rules keep that press from being missed: the button is made
once and kept, and stays on the page while the form is open (out of the way, but whole),
because a browser that sees the pressed control leave the page mid-press can drop the tap;
and the form is brought into view and given the keyboard after the press is finished, not
during it.

## The "Do this next" section

A card of the grid, in the middle of the top row beside Getting started: it says what a
volunteer can do next. It brings its own section (`"section"` in the dashboard file), so it
has a heading of its own and the editor's button in the same row. The section holds two
lists, and they are kept apart.

The card heads the band "Do this next" and carries the band's name in its own heading
row (`"band_title_in_card"` in the dashboard file), so the name and the editor's button
are read together on one row, inside the section's own width. The band's row above it
holds the rule and the mark on the rail, and the name is said once, not twice.

**"From the task board"** holds the work a volunteer is given: the open tasks and user stories
of the projects in `VOLKIT_TASK_BOARD_PROJECT`, a comma-separated list of ids or slugs. The
task board is Taiga: it holds the record, and this app reads it and shows what it says. It is
a read and nothing else: no write, no credentials on the read (no `Authorization`, no
`X-Volkit-Token`), no copy kept here beyond a short cache. A row from the board has no page
of this app's, and the work is done on the board. A volunteer can take a row on here and say
they finished it (see "Board claims" below). `dashboard/board.py` is the read:

- Each project is read on its own, by its number: `GET {VOLKIT_TASK_BOARD_URL}/api/v1/tasks`
  and `/api/v1/userstories` with `project=<id>&page_size=100`, following `X-Pagination-Next`.
  The board ignores a list of projects (`project__in`), so one is never sent, and no server
  filter is trusted: every row is checked here for its project, an open status and the tag.
- The tag is optional. `VOLKIT_TASK_BOARD_TAG` is empty by default and then there is no
  filter on tags: the projects decide who the work is for. Set, it is sent as `tags=<tag>`
  and checked on every row, case-insensitively.
- A slug is looked up once (`/api/v1/projects/by_slug`; the board answers a task list given a
  slug with an error) and its id is kept for an hour.
- The smallest unit is shown: a story with at least one open task is replaced by those
  tasks, which carry the story's title; a story with none is shown itself. A row says if it
  is a `task` or a `story` and names its project; its id is `board:<slug>:<kind>:<ref>`, this
  app's own and never a link.
- Strict projection: the row is built key by key; a field that was not expected is dropped.
  A description is read from the item itself for at most 30 rows a read, the newest first,
  and is never logged.
- One read has 8 seconds in all (`READ_BUDGET`), and no request waits more than 5 or than
  what is left. A project is read whole or not at all; one that fails is logged and left out
  and the others still show. A complete answer is kept for a minute (the sorted ids and the
  tag); an incomplete one, or an empty one because the board failed, for 15 seconds (the
  projects as written and the tag), so a dead board is not asked again at once.
  `board_tasks()` never raises for a board problem: unset, down, slow or unreadable means no
  board rows. A mistake in this app's own code is raised.
- A board item has no page of its own on the board's front end, and no real path is known
  (`ITEM_PAGES` in `board.py` is where one goes), so a row carries no link of its own. Until
  one is known, the row's button in `next/actions.mjs` goes to the board's front page (`board_url`).
  The settings: `VOLKIT_TASK_BOARD_URL`, `VOLKIT_TASK_BOARD_PROJECT`, `VOLKIT_TASK_BOARD_TAG`,
  `VOLKIT_TASK_BOARD_MEMBERS_PROJECT`, and `VOLKIT_TASK_BOARD_WEB_URL` for an item's page when
  there is one.

**Board claims** (`dashboard/boardclaims.py`, table `BoardClaim`, singleton `PointsRule`):
- A claim is `(user, item, title, claimed_at, done_at, points)`. `item` is the row's id,
  `board:<slug>:<kind>:<ref>`, checked by a strict pattern; only projects in
  `VOLKIT_TASK_BOARD_PROJECT` can be claimed. One holder per item (`UNIQUE(item)`): another
  person gets 409 with the holder's name; the same person again is the same claim. Another
  person's name is their full name or empty ("another volunteer"), never their email or username
  (`name_for` in `dashboard/session.py`); this holds for every task and claim. A board assignee or
  teammate whose name on the board is an email address is "another volunteer" or "A team member".
- A claim is made only on an item the current `board_tasks()` read shows open. The board is never
  written to.
- An item the board assigns to somebody else cannot be claimed (409, and the row carries
  `assigned_elsewhere`, so it has no button). The board tells a name only, so it is compared
  with the names this app knows the person by (full name, email, username, in any case), as the
  nav's "open for you" count is. An item the reader already holds here is theirs by the claim's
  user, whatever the board calls them.
- "I finished it": one fresh read of that item (`board_item()`: not cached, 5 s in all, no
  credentials, description never read or logged). Closed (`is_closed` true, or the status's
  `is_closed` true) sets `done_at` and `points` in one transaction. Still open: 409. Unreadable,
  404, timeout, another item's answer: 503, nothing awarded. Who closed it on the board does not
  matter.
- No undo. The holder may let go of an unfinished claim (the row is deleted); a finished claim is
  deleted by nobody, only by the account's deletion (the admin refuses too). A superuser deletes
  an account in the admin, its claims with it, finished or not: a person may ask for that. The page
  says first that the finished work goes too. The admin's history keeps that an account was deleted,
  when and by whom, and not whose it was. For other staff an account with finished work is kept.
- Points: `PointsRule.board_task_points` (one row, pk=1, 1 to 100, default 1, admin change only).
  A claim keeps the value it had when finished. `points.total` = finished `TaskClaim` +
  finished `BoardClaim`.
- Rows in `/api/tasks/` carry `claim` (`null`, or `holder`, `mine`, `done`, and `id` for the
  holder only) and `points`. A person's finished claims show in `/api/activity/mine/` as
  "Finished a board task".
- The board lists open items only, so an item the holder closed leaves the list. The viewer's own
  unfinished claims whose item is not in the list still get a row (before the listed ones; the listed rows they hold unfinished come next): id =
  the claim's item, title = the title kept, `claim` as for a held row, `points` the rule's value,
  `not_listed: true`; project and kind are read from the id, nothing from the board. Never another
  person's claim, never a finished one. The row says the board no longer lists it as open and that
  "I finished it" checks the board; "Let it go" removes the row. While the board cannot be read,
  `not_listed` is `false`: what it lists is not known, and the card already says it cannot be reached.
- Board settings unset: the endpoints answer 404 and no row has a claim control.
- The closed shape of a board item has not been seen on the real board; the code accepts both
  `is_closed` and `status_extra_info.is_closed`, and nothing else counts as closed.

**Claim limits** (`dashboard/claimlimits.py`, singleton `ClaimRule`, set in the admin): one person takes
`per_day` tasks in a day (default 1) and `per_week` in 7 days, today included (default 3), by the server's
date; 0 is no limit. Local and board claims are counted together; an event's steps are not. A claim let go
no longer counts. A refusal is 429 with the reason. The row that was pressed says it, under its button, and so does the
card's status line; a claim, a finish, a letting go or an undo that fails for any other reason is said in the
row too. A refusal that means the row is out of date (finished in the events card or another tab, a claim that
ran out) reads the whole list again, and the reason stays on the row.

The limit is said before it is met. `GET /api/tasks/` carries `claim_limit`: `per_day` (0: none),
`can_claim` (whether another ordinary task can be taken now) and `reason`, the refusal's own
sentence when it cannot, empty otherwise. `claimlimits.refusal()` is the one place that counts and
the one place the words are; the 429 and the list both read it, and the list's read locks and
writes nothing. A task row carries `claim_limited`: false for an event's step, which the limit
does not count. The card says "You can take 1 task a day." in one quiet line above the lists
while `per_day` is not 0, and at the limit every "Claim this task" the limit holds back, the
board's and this app's own, is disabled with the reason under it; an event's step stays open.
The card works nothing out: after a claim or a letting go it asks the list again and takes only
`claim_limit` and each row's `held_until` and `last_day` from it, so "Yours until …" is there as soon as
the task is taken. Only the newest answer counts. Editors are held to the limit like anyone.

**"Added here"** holds this app's own list: the extra, urgent task the board does not
carry. An editor (the staff of this app, `is_staff`) writes it; a volunteer reads it,
claims a task, marks it done and lets it go until it is done. A task has a capacity
(`Task.capacity`, 1 to 500, default 1; the editor sets it in the admin and in the form). With 1
it is held by one person at a time: the others see who holds it by name, so nobody works on the
same task twice, and only the holder can let it go. With more, each person holds it with a claim
of their own and finishes it on their own; the others see only counts (`taken`, `done_count`,
`full`), never names, and a full task shows "Full" and stays on the list. The limit is kept by the
claim view, which locks the task row and counts the claims; the database keeps only one claim per
person and task. The capacity cannot be set below the claims a task has. A task that is done stays
done: with one place everyone sees "Done by <name>", the
server refuses to let it go (409), the holder can undo a done they marked by mistake (the task stays theirs and is open again), and the list puts the open tasks first and the done ones
after, each in the model's order. Each list shows one task to begin with, so a long list does not
stretch the page, and "Read more (N more)" opens the rest of both.

A task with as many places as a task can have (`capacity` at `CAPACITY_MAX`, which is how an event's
steps are made) is open to everyone: the server says so (`open_to_all` on the row, `data-open-to-all` on
the page) and the count of places is not drawn. "Full" still shows if it ever fills. The scripts hold no
number for it.

An event's step with no link to give (`event_steps.is_offered`: Ghost unset, no fundraiser) is left out of
`GET /api/tasks/`, as the events card leaves it out, so the two agree. Whoever holds or finished it still
gets its row: a claim is never lost from sight. Its page still opens; only the list leaves it out.

**A task the reader holds comes first, and is never folded away.** In both lists the server
(`TaskListView`) puts the reader's own unfinished claims first, in the order they had, then the
rest as before; for a task of several places that is the reader's own claim, nobody else's. A
person who holds nothing gets the order unchanged. In `next/tasks.mjs` (`split`) every row the reader
holds unfinished is on show while the list is closed, however many there are; a group where
they hold nothing shows its first row. The button counts the rows behind it, so it is the tasks
less the ones on show.

**A good first task.** `Task.good_first` (off by default) is the editor's word that a task is a place
to begin; it is set where the capacity is set: the form (a tick), the API, the admin. A marked row says
"Good first task" to everyone, first among its chips, and the task's page says it beside "Task". A reader
who has finished nothing yet (`points.total(user) == 0`) gets the marked tasks before the other open
ones, after the tasks they hold, so the tour's "Take your first task" lands on one; anyone with a
finished task gets the order as it was. It is this app's own tasks only: the board's rows are read, not
written, so none of them can be marked.

A task has a deadline (`Task.due_on`): required whenever a task is written or changed (the
form, the API, the admin form), never in the past on a new or changed date, by the server's own
date (`timezone.localdate()`); a save that keeps the date the task already has is allowed. The
column allows no date, so a task written before deadlines is valid, shows nothing, and asks for
a date when it is saved; claim, done, undo and let go need none. A late task is only labelled:
"Due 14 Jan 2027" and "Overdue" (`overdue`, from the server: past its day and not finished by
the reader; with one place, not finished by anyone). It is not closed, hidden or reordered.

The number on that button is the tasks that are waiting behind the ones on show, counted
from the groups that build the rows, so it follows a task that is added, deleted or
opened. A heading is not a task, and only a task row is counted. One click opens every
group, so the button and the page always agree about what is open.

A row's id says where it came from: `local:<n>` for this app's own, `board:<slug>:<kind>:<ref>`
for the board's. Only the number after the colon addresses a task of this app's own, so
one can never be taken for the other.
`dashboard/static/next/schema.mjs` holds the rules of the form and exports `LIMITS`, which a
test holds to the model's own limits; the vendored Zod checks the form before it is sent,
and the server checks it again.

Two editors on one row: a row carries `version`, the form sends it back with the save, and the server
answers 409 when somebody changed the row meanwhile. Its words are shown in the form, over what was
typed, and closing the form reads the list again. What an editor types is not lost to the dialog. In the three forms (a task, an event, a post)
Escape, Cancel, the x and a press on the backdrop ask before they close one with something typed and
not saved ("Keep writing" is the way back); an untouched form closes at once. A press on the backdrop
is one only when it begins and ends there, so selecting text past the edge does
not. A save belongs to the form it was pressed in: closed before it was sent, nothing is written
and the card says so; an answer that comes after another form was opened leaves that form alone.

**A claim runs out.** A claim that is not finished is held for `PointsRule.claim_days` (1..365,
default 5, the admin's), or for the task's own `Task.claim_days` (admin only) when it has one.
Past that it is let go when the work is next listed or taken (`dashboard/expiry.py`), and the holder
is told the day ("Yours until …"), and on its last 24 hours that less than a day is left, in the
warning colour, on the row and on the task's page (`last_day` in the API). Nobody is told after it ran
out: the claim is gone and nothing is kept of it. A done that is taken back after its days ran out is held again
(`expiry.restarted`): dated a day ago, so that it does not count as today's claim, or now when the hold is one day. It counts among the 7 days' claims, because it is held work again, and "You took it" gives the new date. A board claim is let go only while the board still lists its item
as open: one that left the list may be closed, and its holder still has "I finished it". A finished
claim is never let go.

**Points.** `Task.points` (`POINTS_MIN`..`POINTS_MAX`, 1..100, default 1) is set by the editor where the
capacity is set: the form, the API, the admin. Marking a task done writes `TaskClaim.points = task.points`
in the same transaction as `completed_at`; undo clears both; a database check (`claim_points_iff_done`)
holds the two together. A later edit of the task's points does not touch a finished claim. A person's total
is `points.total(user)`, the sum of their finished claims, worked out on read and never stored; archived
tasks count, onboarding gives none. `/api/nav/` adds `me.points` (an integer) and `nav.js` shows it beside
the name, hidden at 0. After a finish or an undo on the page (`next/claims.mjs`, `task.js`, `events.js`) the card says
`kit.changed('points', id)`, and the bar reads `/api/nav/` again and repaints the chip only; where no card
says it, the bar is as it was. Levels and certificates do not read it.

## A task's own page

`/tasks/<id>/`: what a volunteer is to do, and what they can do with it. It is not a public
page like a post's: it says who holds the task and whether it is done, so it needs a sign-in.
The facts are the server's — the full description, the team, the tags, how long it takes, what
it earns — and the actions are the volunteer's own: claim it, let it go, or mark it done. A task of several places shows counts, no names, and
"Full" when no place is left. With a deadline it says "Due 14 Jan 2027" and, beside it, "Overdue"
when the server says the task is past its day and the reader has not finished it. A task with
no date says nothing of one. When the reader took it and finished it is given in UTC, and says so.
A task that is an event's step gives the step's link (`tasks.step_link`: `url`, `label`), read from the
event each time and never stored, under the words the events card uses, in a new tab: on the page under
the description, and on its row in "Do this next" (`step_link` on `/api/tasks/` rows, `null` for any other
task). A test holds the words to `events.js`.
A task's own link (`Task.url`) is shown at the foot of the page as "Link" with its host: it is whatever
the editor gave, not always the task board.
`dashboard/static/task.js` is the row of buttons under them. An act has one name: the buttons are
"Claim this task", "I finished it", "Let it go" and "undo done", words the list in "Do this next"
writes too, and a test holds the page's words to the card's (`next/`).

The description keeps its lines, as it does in the list (one rule in `css/next.css` for both):
a line break and a blank line are shown as written. It is text and stays text: no markup is
made of it. The one thing made of it is a link out of an `http` or `https` address written in
it (the owner's call), in a tab of its own, with the address as its words: the `linked` filter
on the page and `linked()` in `next/dom.mjs`, the same two rules. Every other word is escaped or set
as text, so a tag in a description is shown, never run.

The page has a "Back to the dashboard" link at the top, the same link as the **Add people**
page's (`.people-back`), on every state of the task: taken, done, archived, over.

The page stays true after a press. Every sentence is the template's, written once: the parts a
press changes (the status line, "Yours until …" or the last day's line, when the reader took and finished it, what it
counts toward) are marked `data-task-live` and are always on the page, hidden while they have
nothing to say. After a claim, a done, an undo or a let go, the element reads the task's page
again (`GET /tasks/<id>/`, one read, the newest one counts), copies the text of those parts with
`textContent`, and takes its own `data-*` attributes from the fresh page, so the buttons and the
counts follow too. No node of the read page is put on this one, and nothing reloads. A page that
cannot be read again leaves the buttons as the press left them and says to reload.

A task that has been marked as done counts toward the certificate the editor chose for it
(`Task.certificate`, empty: none): the certificate is for work that was finished, not for
work that was taken on. The page's certificate line says what is left in the certificate's own
terms (`certificates.toward()`, the numbers of the card's own row): "1 point to Gold" for one with
levels, "2 of 5 done" for one counted by its tasks, and nothing after the name once every level
is reached. The staff see what has been done on `/tasks/completions/` (50 a page, newest first), and can
take a task off the board from there (the page asks first): that archives it (`active=False`), it does not delete it.
A task that has a claim, finished or not, is never deleted (`TaskClaim.task` is `PROTECT`; the
editor's `DELETE /api/tasks/<id>/` answers `200 {"archived": true}` for it, and a task nobody
took is still deleted). An archived task is off the list and cannot be claimed or finished; its
page and `GET /api/tasks/<id>/` open only for someone who holds a claim on it, and answer 404
to anyone else. A finished claim is never lost, so points and progress never go down.

## The certificates

The onboarding certificate, "Volunteer, Raise the Voices", is complete when the person has
ticked every step. It has no button and nothing is issued for it (the owner's call): the card
congratulates the person, and no text promises a certificate.

Every other certificate is a `Certificate` row an admin edits in the Django admin: its name,
`tasks_required` (how many of its tasks a volunteer finishes) and whether it is offered. There
is no number in the code. A person's progress is their finished claims of tasks that point at
the certificate, capped at that number; only taking back the done lowers it (an archived task's finish still counts).

At the number the row is `ready` and the card shows "Request certificate". The server decides
(`POST /api/me/certificates/<slug>/request/`: 409 below the number, and 409 for a second ask),
and writes one `CertificateRequest` per person and certificate. Staff (`is_staff`) read
`/certificates/requests/` (50 a page, what waits first): who asked, when, and the names of the tasks they finished. They
paste a link to the certificate wherever it lives (http or https, at most `CERT_LINK_MAX`) and
press Issue (the page asks first; `POST /api/certificates/requests/<id>/issue/`). Only the link, `issued_at` and
`issued_by` are kept; staff may instead press Reject (`POST /api/certificates/requests/<id>/reject/`, a
required reason the person reads; Enter in the reason is Reject, never Issue): the row is kept with `rejected_at`, `rejected_by`, `reject_reason`, the
card says "Not approved" beside the request button, nothing earned is taken away, and asking again opens the
same row. Nothing is uploaded and nobody is emailed. A press after the session ended says so and keeps what was typed; signing in in another
tab is enough to press again. The row then reads `issued`
with the link. Issued is read from the request row, never worked out again, so a task that is
archived or taken back later does not take it away. Nor does a change of the certificate: one that is switched
off, given levels, or loses them, no longer shows what it issued before, so that gets an `issued` row of its own,
after the others, with its link and nothing to ask for (`_kept_certificate`). The row's states are `in_progress`,
`ready`, `requested`, `issued`; the card says so when nothing is started and nothing is asked.

**Publishing on LinkedTrust.** With `VOLKIT_LINKEDTRUST_CLIENT_ID`, `_CLIENT_SECRET` and `_URL` all set
(`linkedtrust.on()`; the address falls back to `OIDC_ISSUER`), the link is optional on issue. A given
link is the manual path and publishes nothing. An empty link publishes one claim (`POST {base}/api/claims`,
client id and secret in headers, subject `{base}/user/<Identity.sub>` for the current issuer, a number only;
a person with no such identity is refused and the link is pasted), then the claim is read back (`GET`, no
credentials) and must carry a `proof`: LinkedTrust saves an unsigned claim without saying so, so one without is
deleted and nothing is issued (fail closed; so is an answer with no claim id). A claim this call made that cannot be read back is
deleted too. A duplicate answer (409 `DUPLICATE_CLAIM`) is the same claim, so a second press is safe; it was there before
and may be issued already, so it is deleted only when it is read back with no proof, never for a failed read. The call is made before, and outside, the
single `UPDATE` that issues; that one writes `issued_at`, `issued_by`, `link` (the claim's public page,
`{base}/api/share/<id>`) and `linkedtrust_claim_id` together, and a lost race answers 409 and leaves the claim. If the person's account was deleted while the claim was being published, the row is gone: the claim is withdrawn at once and the answer is 409 "the account was deleted"; if that withdrawal fails the answer says the claim is still public, with its id, and the id is logged (nothing else).
A failure answers 502 with a short message and nothing issued. The claim holds no name or email. The volunteer's
card says so before they ask (`linkedtrust` on `GET /api/me/certificates/`): pressing the request is the consent. The words (your LinkedTrust ID, the level or the certificate's name, the date) are one list in `linkedtrust.py` (`FIELD_OF`, `note`); `tests/test_linkedtrust_consent.py` fails when the card's sentence or the payload's fields drift from it. The hint on the staff page is said once, above the list.
The secret is never logged, returned or put in an error.

**Levels.** A `Certificate` may carry `silver_points`, `gold_points`, `platinum_points`: all three empty
(it works by `tasks_required`, as above) or all three set, strictly ascending, `CERT_POINTS_MIN`..`CERT_POINTS_MAX`
(`clean()` and the check constraint `certificate_levels_all_or_none_ascending`). The names and their order are
code (`LEVELS`, `LEVEL_LABELS`); the numbers are the admin's; `tasks_required` is ignored. A level is unlocked
when `points.total(user)` (all finished tasks, whatever certificate) reaches it, or when its ask is issued; worked
out on read, never stored. The row's `level` is the highest unlocked. `CertificateRequest.level` ("" for a
certificate without levels) and the unique (user, certificate, level) make each level its own ask, asked once, in
any order: reaching Gold does not lose Silver. `POST .../request/` takes an optional body `{"level"}`: 400 if it is
not one of the three, 409 if the points do not reach it or it was asked for; with no body the server picks the
highest level the points reach (409 below Silver). An issued level stays whatever the points do; an open ask
follows them: below its points the level is `locked` again (the row stays, the unique holds, so it cannot be
asked twice) and `requested` again when the points return. There is no block on issuing: the staff verify the
tasks. Issue is unchanged, per request. The row adds `level`, `level_label`, `next_level`, `history`, and
`levels`: always three entries `{level, level_label, points, state}`, `state` `locked`, `ready`, `requested` or
`issued` (issued adds `issued_at`, `link`). Row `state` is `ready` if any level is ready, else `requested`, else
`issued`, else `in_progress`; `issued_at` and `link` are the highest issued level's. `progress` and `target` are
points, counted toward `next_level`: the first level above the highest one held, never one below it. The note of a
`ready` row names every level that can be asked for ("You can ask for Silver and Gold now."). The card has a line for each level that is not locked (its own button, "Asked for", or a link) and the
counter to the next; a locked level the person asked for (`asked` on the entry: the points went back down) keeps a
line too, "Asked for. It needs N points again before the team can issue it.", so an ask never vanishes unsaid. An ask that was taken is said at the card's foot (`role="status"`), and two asks close together
keep each other's answer. The card reads its list again when another card of the page says that the points changed; it writes the level's name as text; its
colours are `--theme-level-*`. There is one certificate, Case Advocate, and it has the levels: migration 0030 starts its row at Silver 2, Gold 3, Platinum 5, only when the row has no levels, and the admin changes the three numbers whenever they like. The badge beside the name is the highest level the team has *issued*, and nothing before.

The staff read how many requests wait in the row at the top of the home page (see
"The way into the control dashboard").

## The way into the control dashboard

**The staff pages reach each other.** The list is written once, in `dashboard/staffpages.py` (label, URL name, who is
offered it): Volunteer numbers, Finished tasks, Certificate requests, Add people (all `is_staff`), Account deletions
(`is_superuser`). The account menu and `_staff_nav.html` both read it. `_staff_nav.html` is a `<nav aria-label="Staff pages">`
of plain links, the current one `aria-current="page"`, no counts, on all five pages; each of them also has "Back to the
dashboard" above its title. A volunteer is offered none, and the 403 page carries none of it. A link grants nothing: every
page checks the person itself. A page added to the list must include the partial; a test fails when it does not.

The people who help run the site get one compact row at the top of the home page, above the
heading row (`dashboard/templates/dashboard/_admin_strip.html`): "You help run this site", then
its links. It is the only place on the page for what is theirs to do, so it stays one line (two
or three on a phone) and "Do this next" stays near the top. The server decides who sees what:

- `is_staff`: "N certificate requests waiting", to `/certificates/requests/`. The count is
  `certificates.open_requests()`, read for the staff only, so a volunteer's page makes no query
  for it; at zero the link stays and says none are waiting. The nav's account menu reads the same
  function.
- `is_staff`: also when the nightly backup was last made (`dashboard/backups.py`), as text and not a
  link. It reads the names and times of the files in the `backups` folder beside the app, nothing in
  them. Past 36 hours it says "No backup since …" in the warning colour; a folder with no nightly copy
  and a folder that cannot be read each say so. It does not say that a copy can be restored.
- `is_staff`: also "Volunteer numbers", "Finished tasks" and "Add people". No count is computed for these links.
- `is_superuser`: also "N account deletions waiting", to `/people/deletions/`, only while something waits (`deletions.waiting()`, read for superusers only); and "Open the control dashboard", to `/admin/` (the Django admin), so nobody
  has to know the address.

A volunteer gets no markup for it, and it is on the home dashboard only. It carries no
permission; each page checks the person itself.

**The admin's own pages** say things in plain words. `dashboard/adminsite.py` puts the tables under
headings by what they are for (`GROUPS`); it hides nothing, and a test fails when a new table has no
heading. The links under "Needs a person" open exactly the rows they count. A delete of a task someone
took, or of a person with finished work, is refused with the reason (`KeptRecordMixin`). Everyday
content (tasks, events, posts) also has forms on the dashboard for `is_staff`; the rules, the
certificates and people's permissions are changed in the admin only.

## The Amplify section

A card of the grid, on a row of its own under the top row: the posts a volunteer can share. It brings its own
section (`"section"` in the dashboard file), so it has a heading of its own and the
editor's button in the same row. A post says who it is from, the facts it holds and where
it points. It holds the link and the facts, never words to post: the words are the
volunteer's, and nothing here is written for them to copy and paste. The list is this
app's own for what is written by hand: an editor (the staff of this app, `is_staff`) writes
it in the page or in the admin, a volunteer reads it. Beside them are the site's own latest
public posts, read from Ghost (`ghost.client.public_posts`, the Content API, cached five
minutes): one list, newest first, the latest ten, each item with a quiet tag, "Ghost" or "By
hand". Ghost is read only and nothing of it is stored: a Ghost item is from "Raise the
Voices", its words are Ghost's excerpt cut to 300, its facts the day it was published and
up to three tags, and its share link is Ghost's own address, never a page of this app (the
`/amplify/<id>/` page is for hand posts only). Ghost unset or down leaves the hand posts. A
post that is not offered is not on the board. With no post to share, the section stays and says so; an editor also has the button to add one. Three posts are on show to
begin with; "Read more (N more)" opens the rest, as in "Do this next". `dashboard/static/amplify/schema.mjs` holds the rules of the form and exports
`LIMITS`, which a test holds to the model's own limits; the vendored Zod checks the form
before it is sent, and the server checks it again.

The form says that a post is public and to leave out private case details, and the example in the
facts field names no person: the facts go on the public page and into its link preview.

Every post has a page of its own, `/amplify/<id>/`, and that is the link the share buttons
(Share…, Bluesky, X, LinkedIn, WhatsApp, Copy link) carry: a real page, with the facts on it and
where the post points, and the Open Graph tags a link preview needs. The page is public,
because a post is made to be shared; the address is built from the request, so it is right
on whatever host this app is answered on. Delete in the page only takes a post off the board; its link then says it is no longer
offered (`amplify_gone.html`). A share is written down per person (`PostShare`),
and the card says "Shared" beside a post this person has shared; nobody else sees it. The number beside the
title is the posts of the list they have not shared yet (`amplify.waiting`). A
share of a Ghost post is the post's id (`ghost:<id>`) in `PostShare.ghost_id`, with no post
key; exactly one of the two is set, and only an id in the current read of Ghost is accepted.
`/api/activity/mine/` lists it, titled from the cached read while the post is in it.

## The "Ask a company to help" card

A card of the grid, beside the posts in the Amplify band (`ask` in the dashboard file): the
asks a volunteer can put to a company. Its section is `dashboard/templates/dashboard/ask.html`.

An ask holds the company, the facts and a quote that is a **starting point**. This is the
one place in this app where the editor writes words for the volunteer: the volunteer is
meant to change them. The quote says so on the page, and the note under it says whether it
is the editor's starting point or the volunteer's own words.

The editor writes three more optional fields: `region` (where the company operates, under
the name), `reason` (why we ask, a short paragraph above the quote, set apart from it) and
`facts_checked_on` (shown as "Facts checked <date>"). The ask's `link` shows as "Source", an
https link in a new tab. The reason is context, never words to post: the share links carry
only the volunteer's draft or the editor's quote. An empty field draws nothing.

The volunteer's words are theirs alone: `CompanyAskDraft` holds a copy of the text, unique
on (user, ask), the same shape as `TaskClaim` and `PostShare`. No page shows them to anybody else, and the
admin says only who has a draft, for which ask and since when. The card says "Other volunteers and editors do not
see them", not "nobody": whoever runs the server can read its database.
Nothing the volunteer writes ever changes the shared ask. The two share buttons carry the volunteer's own words once they have written some, and the editor's quote otherwise.

"Edit the draft" opens the editor in the place of the quote, in the card: a box to write
in, with Save and Cancel under it. No modal, no jump. `dashboard/static/ask/schema.mjs`
holds the rules of the form and exports `LIMITS`, which a test holds to the model's own
limits. Words not yet saved are never thrown away: another ask's "Edit the draft" or "Back to the
suggested words" sends the person back to them first, and when the session has ended the link to sign
in opens a tab of its own, so the words stay in the box to be saved after.

Optional `x_handle` and `bluesky_handle` are mentioned under the words in the X and Bluesky
links, and the card says so. "Copy text" copies the words; "Back to the suggested words" deletes
the person's draft on a second press. Posting or copying writes a `CompanyAskShare` (one per
person and ask), and the person's activity lists it.

The list is this app's own, and an editor (the staff of this app, `is_staff`) writes the
asks in the admin — there is no button to add one on the page. An ask that is not offered
is not on the board, and with no ask at all the card stays and says so. An ask a volunteer
wrote words for, or put to its company, is never deleted: `DELETE /api/asks/<id>/` takes it off
the board (`200 {"archived": true}`) and the admin refuses the delete, so their words stay.

## The "Cases that need a voice" section

A card of the grid, on the band under "Do this next", beside "Your team": the cases that are
waiting for a report, and what a volunteer can do about each one. It brings its own
section (`"section"` in the dashboard file), so it has a heading of its own, a short
line under it, and a note under the list. The rows come from the cases app, which
keeps the records and decides what may be shown: the name at the level the case
publishes it (a case whose level is blank publishes the full name, as the public case
page does), a disclosed location, no location where the case withholds one. A place
that comes as the bare word "unknown" is not a place and is left out of the row the same
way; the status is the case's own word and stays. VolKit
copies nothing and decides nothing about what may be seen.

Each row says the name, the status and where the case is, how long ago it was last
reported on, and the one thing a volunteer can do: "Search for news". The name goes
to the case's own page in the cases app, in a new tab, and so does "Search for news":
that page is where what a volunteer finds is written down. A case with no page has no
action. How to do it is taught on the volunteer guide, whose address this app's own
backend holds, and the card links to it once, under the list ("How to search and
report", `.cases-how`); with no guide the line is not there. In a wide card the row is one line,
a column for each part, so the days stand at the same edge down the column; in a narrow
one it is three lines: the name, the status and where the case is, and the days with the
action. The card, not the window, decides which.

The band's name is above the card, so the card has no title row. The grid's own controls (move,
hide, the place to drag by) stand in the card's top edge, `.cases-grip`; on a touch screen, where
they are always in sight, they keep a row. Every other card keeps move and hide in its top corner
with a mouse, out of the heading's row, and in that row on a touch screen.

The list shows six cases at a time, whatever the cases app sends. Under it a row says
"Previous", the range ("7–12 of 165") and "Next"; Previous is disabled on the first page
and Next on the last. The pager is under the list, right under the last row, and the note
comes after it. The rows of a page are not all as high, so the pager moves a little from
one page to the next; that is chosen over a list that holds the height of its tallest page,
which left an empty space under a short page. The page does not scroll on a
turn. The page the person is on is kept in memory only: a reload starts at the first page,
and no address, no storage and no link shape holds it. With six cases or fewer there is no
pager. Only the rows of the page are on the page.

With more than six cases there is a search box above the list. It searches, in the browser, the
cases already loaded, by what a row shows (name, status, place) and by the place's country
as the cases app sends it, so "sudan" finds a case whose row says only the town: no
request, and the term is kept nowhere. With nothing to show the card stays and
says so in one quiet line.
**`<rtv-my-cases>` ("Cases you follow") shows an invitation instead:** with an empty list a calm
line and `a.my-cases-find`; it still hides on error, `!ok` and no `data-up`.
Its class names (`.my-cases-*`, listed in `docs/cases-card-contract.md`) are the contract with the
cases app, and its styles live in `css/my-cases.css`, not `volkit.css`.

The staleness steps (a case that has gone 30 days without a report is stale, 90 is
urgent) are the cases app's own, so the card and the app that holds the case say
the same thing about it.

## The "What happened" section

Two cards of the grid on one band, "What happened": **News** and **Your activity**, what is
new and what the signed-in person has done. Each brings its own section and stays when it
has nothing to show, with its heading and one quiet line. `/d/activity/` holds both in one card, headed
"Raise the Voices, your team, and you": the page's own heading already says "What happened".

The two lists are kept apart on purpose:

- `/api/activity/mine/` is this app's own record of the person's doings, read from this
  app's tables only: the tasks they claimed, the posts they shared, the onboarding steps
  they ticked. Their own, and nobody else's.
- `/api/news/` is what is new: this app's own site posts, from Ghost.

The other apps' own components are the third source. Each reads its own backend and says
what it found on an event on the page (`rtv:activity`); the browser puts the lists
together. No app's backend calls another's: VolKit never asks the cases app what it has,
and the cases app never asks VolKit. An app's component is mounted inside a section by a
card marked `"in_section": true` in the dashboard file — that card is not a card of the
grid, it has no place on it, and the section renders it with the app's own backend and
page on it (`data-up`, `data-app`). The card's id is its name in the section template, so
it holds no dash: `app_cards.cases_activity`.

An entry says what it is and when it was, and points at where it is. The times come from
`created_at` and `published_at` — the datetime the row was written — so the feed reads
"2h", "today". The cases card's staleness is a different thing and uses `Report.date_start`,
a date, and reads "94 days".

The two columns draw their rows differently, and each row builder is its own:

- A news row is the dot that says what it is, what it says, and the time at the end.
- A row of the person's own list is the date on the left, what they did in the middle, and
  the kind of thing it was on the right. The dates line up down the column, so the row is a
  grid with a fixed date column. There is no dot here: the badge says what kind of thing
  it was, so the kind would be marked twice.

The kind of thing is a fact about the kind, so the server sends it: every entry carries a
`label` ("Claimed a task"), and the card shows it as quiet grey text. A kind with no label
draws no badge and leaves no gap. Another app's entries bring their own labels, so the card
holds no vocabulary of its own.

The whole feed has a page of its own, `/d/activity/`, and "See everything →" points at it.

## Volunteer numbers

`/people/progress/` (`dashboard/progress.py`, `dashboard/templates/dashboard/progress.html`) is for `is_staff`: signed out goes to
sign-in, a volunteer gets the 403 page, and the check runs before anything about people is read. Server-rendered, no script, no
chart. The numbers are on top, counted in two queries however many people there are; each is a link to the people behind it, who
are listed under them ("The people", below).

**Who is counted.** The base is every active account that is not `is_staff`, not `is_superuser`, and whose
`VolunteerMilestone.first_signed_in_at` is set. A person who signed in twice counts once.

- **The number to watch** stands first, on its own: the share who finished a first task (a `TaskClaim.completed_at` or a
  `BoardClaim.done_at`) within `progress.FIRST_WEEK_DAYS` (7) days of their first sign-in. It is out of the base whose first sign-in was 7
  days ago or more and is not an estimate: an estimate is the day the account was made and says nothing of how long the person took.
- **Signed in**: the base.
- **Took a first task**: the base with `first_claimed_at` set. A claim that was let go or ran out still counts.
- **Finished a task**: the base with a `TaskClaim.completed_at` or a `BoardClaim.done_at`. Each person counts once; event steps are task claims.
- **Came back after 30 days**: the base with `last_login` at or after `first_signed_in_at` plus 30 days (`progress.RETURN_DAYS`).
  Its denominator is only the base whose first sign-in was 30 days ago or more. The percentages of the second and third are of "Signed in".
- **Added, never signed in** (a line of its own, outside the base): active non-staff accounts with no `Identity` and no first sign-in date.

With nothing to divide by there is no percentage and the page says there is nobody to count yet.

**Where the dates come from.** `VolunteerMilestone` holds `first_signed_in_at`, `first_sign_in_estimated` and `first_claimed_at`, because an
unfinished claim is deleted when it is let go or expires, and `date_joined` is the invite date for a person added by the staff.
`milestones.signed_in` runs in the sign-in callback after `login()`; `milestones.claimed` runs in the same transaction as the new
`TaskClaim` or `BoardClaim`. Each sets its column only while it is empty, so a date never changes, and both are safe to repeat and to
race. The migration filled the table for people who already existed: a person with an `Identity` got `date_joined` as the first sign-in,
marked as an estimate (the page says how many are estimates); the first task is the earliest claim still held. Claims deleted before the
migration cannot be recovered, so a person who took a task and let it go earlier is not counted as having taken one. The table is read-only in the
admin, under "Technical records", and is in the download of "Your data".

**The people.** `?group=` names the group listed under the numbers (`dashboard/followup.py`), 50 a page, newest first. A group
behind a number (`signed-in`, `first-task`, `finished`, `first-week`, `returned`, `never-signed-in`) reads the same rule as the number, so the two
cannot disagree. "Needs follow-up" has three groups, from the base without anyone whose `DeletionRequest` waits:

- **To welcome** (`new`): the first sign-in, not an estimate, was less than `NOT_STARTED_DAYS` (7) days ago. Each row says by when somebody of the
  team writes to them: `WELCOME_HOURS` (48) after it, and "Welcome was due" once that has passed. The editors' row on the home page says how many there are, and nothing when there is nobody.
- **Not started** (`not-started`, shown when the address names no group or an unknown one): no `first_claimed_at`, and the first
  sign-in was `NOT_STARTED_DAYS` (7) days ago or more.
- **Stopped** (`stopped`): a `first_claimed_at`, and the last sign-in was `STOPPED_DAYS` (21) days ago or more. With no `last_login` the
  first sign-in stands for it. A session lasts three days, so `last_login` can be up to three days older than the last visit.

A row has the name ("No name given" when there is none; the email never stands in for it), the email as a `mailto:` link, the last and
first sign-in (an estimate is marked) and the first task; a person who never signed in has the day they were added instead. What
people shared, drafted, asked for or earned is not shown. The page only reads: it sends nothing and does not keep who was contacted.
"Your data" tells a volunteer what the editors can see.

## Your data

`/me/data/` (`dashboard/mydata.py`, `dashboard/templates/dashboard/my_data.html`) is a page for anyone signed in: a
volunteer who has not finished onboarding, staff and a superuser alike. Signed out goes to sign-in and back. It is
server-rendered with plain forms and CSRF and loads no script of its own. It shows, in order: what is kept (the name and
email on the account, the join date, the last sign-in ("not recorded" when there is none), the LinkedTrust sign-in ID ("none" when the account has no identity), the first sign-in (marked as an estimate when it is one) and the first task date ("not recorded" when there is none), and counts of the tasks and board items taken and finished, points, certificate requests, posts
shared, own words for company asks, asks sent, ticked getting-started steps and saved layouts), one sentence on what the team's editors can see to follow up and one on where other volunteers see the person's name; "Download my data"; and
"Delete my account".

**Where it is found.** Three places, all named "Your data" and all in the same tab: the account menu (`me.data_url`), a plain link in the
home page's heading row (`.dash-head` in `dashboard.html`, the home dashboard only, after the tour button) and, in the footer, the first
link of the "About this site" group. The heading link is drawn by the server, so it does not wait for the grid or for JavaScript, and it is
not a card: no layout holds it. It looks like the tour button (an outlined pill, theme variables), so it stays quieter than "Do this next",
and on a touch screen it has the full tap height.

**Deleting is a request, never immediate.** `POST /me/data/` with `action=request` needs the "I understand this cannot be
undone" box (without it, 400 and a line in the form) and makes one `DeletionRequest` for `request.user`. A second press
changes nothing and makes no second row. The box to withdraw public LinkedTrust certificates shows only when the person
has a certificate request with a `linkedtrust_claim_id`, is never ticked, and is kept only when there is one. While the
request waits the page shows its date, whether the certificates will be withdrawn, and "Cancel my request"
(`action=cancel`, which deletes the row, and says so when certificates were already withdrawn: those stay withdrawn). Every write is POST only and acts on `request.user`; no user id is read from the client.
A press after the session ended goes to the sign-in and does nothing; the page the person comes back to says so (`?unsent=1`,
`session.to_sign_in`), and Add people does the same. Nothing of what was typed is kept.

The page says: an admin reviews the request and no time is promised; finished tasks, points, certificate records,
drafts and shares are deleted with the account; the LinkedTrust account, the CRM user (only where `crm_on()`), the task
board membership (only where `board_on()`) and the Ghost articles are not; public certificates stay public unless the person
chooses to withdraw them; backup copies keep the data for a while (no duration: pre-migration copies are kept by number, not by age);
signing in again makes a new, empty account. `VOLKIT_PRIVACY_URL` is linked when set.

**The download.** `/me/data/download/` (`dashboard/mydownload.py`) is a signed-in GET that answers one JSON attachment, `Cache-Control:
no-store`, named `my-data-<date>.json`. It is a page view, not an `/api/` endpoint, so CORS (`/api/` only) sends nothing for it. It
holds the account (name, email, username, joined, last sign-in, staff), sign-in identities (issuer, sub), the onboarding state with
its tour and notification times, dashboard layouts, task claims and board claims with the points total, certificate requests (certificate,
level, dates, link, reject reason, `linkedtrust_claim_id`), post shares, company ask drafts in full, company ask shares, and the waiting
deletion request. It leaves out the password hash, session data and anything about another person (who issued or turned down a
certificate). It reads this app's tables only, and `not_in_this_file` names the systems it does not read. `EXPORTED` and `EXCLUDED` decide every relation to the
user model; `tests/test_my_data_download.py` fails on a relation that is in neither, so a table added later is not forgotten.

**The superuser's page.** `/people/deletions/` (`dashboard/deletions.py`) is for a superuser: signed out goes to sign-in, anyone else
gets `PermissionDenied`. It lists the waiting requests, oldest first: name, email, date, finished work that goes, whether the certificates
are to be withdrawn, and the places to clean by hand (CRM, task board, Ghost) with a link where the address is known. It says the list is to
be noted down first, since the email is gone afterwards. "Review and delete" opens `?confirm=<id>`, which asks; its POST (`request_id`):

1. refuses a request that is gone, and a superuser's own account (another superuser deletes it);
2. with `withdraw_claims`, withdraws each claim that has an id (`linkedtrust.withdraw`) and clears its `linkedtrust_claim_id` at once, so a retry
   carries on; an answer that the claim is gone already counts as done;
3. deletes nothing if a withdrawal fails or LinkedTrust is not set up while claims remain, and says why;
4. in one transaction locks and re-reads the request (cancelled meanwhile: nothing is deleted) and locks the person's certificate rows; with
   `withdraw_claims`, a row that holds a claim id now (a certificate published after step 2 listed the claims) deletes nothing and says to press
   again, and that press withdraws it; then takes the name out of the admin history
   (`forget_in_history`: also from the entries of records that were gone before, and of others that hold the address), leaves one history entry, "a deleted account", for who deleted it and when, and deletes the account.

No network call is made inside the transaction. Withdrawing stops after `deletions.BUDGET` seconds (20, under gunicorn's 30) and tells the
superuser to press again. No log line holds a name or an email. If the email is in `VOLKIT_ADMIN_EMAILS`, the confirmation warns that signing
in again makes the person an admin again until it is taken out of the setting.

`/admin/` is another way to delete an account, so `PersonAdmin.get_deleted_objects` refuses both the single and the bulk delete of a person whose request asks for
the withdrawal while claims remain, and points to `/people/deletions/`. Everything else in `PersonAdmin` is as it was.

**LinkedTrust.** `linkedtrust.withdraw` sends `DELETE /api/claims/<id>` with the client id and secret. From LinkedTrust's public source
(`deleteClaim` in its `src/api/claims.ts`): the client that issued a claim may delete it, signed or not, the proof is not looked at, and a claim
that does not exist answers 404 with JSON `{"success": false}`. **Not verified against the live service**: it was never called, only the stand-in in `tests/linkedtrust_fake.py`. A refusal (403) or any
other answer raises and stops the deletion.

## The nav bar

`dashboard/static/embed/nav.js` is `<site-nav>`, mounted on this app's pages and on any
other app that loads the file, so every place looks like one. The bar is one row: the
site's name on the left, the places a volunteer goes to in the middle, and the person who
is signed in on the right. The name opens a menu with what is known of them and Sign out,
which lands on the sign-in page: it says that the person may still be signed in to LinkedTrust.
When `/api/nav/` cannot be read the bar still has "Home" and the button for the light and the dark page.
Up to 1400px, a laptop, the team and the month give way to the places, and a row that is still too
long takes a second line: the bar never pushes the page sideways.
Below 1100px the places would not fit in that row, so they go behind a "Menu" button and
open under the bar. On a phone the site's name may take a second line, and at 360px and under
the points give way, so a page zoomed to 400% does not scroll sideways.
The person's button shows their initials, and its name holds both ("Aya Almadhon, AA"): who works by
voice says what they see.
A place is words on the bar's own ground: its name, and no box, no fill, no icon, no mark
of what it is and no arrow. Beside the name is the place's note, on the same line: how many
of the board's items (an open task, or a story with no task to do) are this person's, how many cases need attention, the
channel the team talks in, the name of the person to ask. The page you are on has a ground
of its own.
Its facts come from `GET /api/nav/`: `site`, `places`, `me`, `login_url`, `tools`.
`me.data_url` is the absolute address of `/me/data/`, for everyone signed in: the account menu draws "Your data" under the name, above the editors' group and Sign out, and an answer without the key draws no link. `me.links` is the server's list of staff pages for the account menu, under the name and above Sign out, headed "For editors": empty for a volunteer, so the menu is as it was; for `is_staff` the pages of `dashboard/staffpages.py`, in its order: Volunteer numbers, Finished tasks, Certificate requests (with the number still open), Add people, and Account deletions for a superuser only; then the Django admin, only for a superuser or someone with a `dashboard` permission. `places` in the `/api/nav/` answer is not drawn by `nav.js`, so a staff page is never put there to be reached.
The bell stands in the bar's right-hand group between the light/dark button and the person, for someone signed in.
Its mark is drawn in CSS, and the count on it is `me.unread` from `GET /api/nav/`: hidden at 0, "9+" above 9, and
the button's name says it ("Notifications, 3 unread"). A server that sends no number gets no bell. The count is
read with the bar and not again: nothing polls. Opening the bell reads `GET /api/me/notifications/` and shows the
list; only once it is shown does the bar `POST /api/me/notifications/seen/` (`X-Embed: 1`) and clear the count, and a
POST that fails keeps it. Rows that were unread stay marked, with "New", while the list is open. A row is a title,
a detail line when there is one, a time, and a link. The time is how long ago for a certificate, and the time left for a reminder (an entry with `due`): "Starts in 19 hours" for an event, "Ends in 19 hours" for a claim, rounded down, in minutes under an hour and "less than a minute" under one; once `due` has passed while the page is open it says "Started" or "Ended". A link to another site opens in a tab of its own, this app's pages
stay in the tab. A list with nothing says "Nothing new."; a list that cannot be read says "Your notifications could
not be loaded." and is never drawn as an empty one. It follows the account menu's rules: `aria-expanded`, Escape
closes it and returns the focus, a press elsewhere closes it, and opening one of the two closes the other. Below
600px the list spans the bar. `dashboard/notifications.py` works the list out from existing rows on each read (a
certificate issued or turned down in the last 30 days, a claim of a task here or on the board on its last day, an
active event starting within 24 hours; it is new 24 hours before it starts, or when it was last changed if that is later); the only thing stored is `OnboardingState.notifications_seen_at`.
`dashboard/nav.py` holds who is signed in and the notes; `dashboard/navtools.py` holds the
places, each one from a setting or from the onboarding guide's own URL, and the kind of
each. A tool with no URL is left out. One address is one link: a place whose address the
bar already shows, for the same kind of place, is left out of it. Two places that are not
the same place keep their own rows even when a deployment points them at one address —
the guide and the team chat are two places, and one of them silently vanishing would be
worse than one address being a link twice. A place an admin has written down for one of
them is a link to it; a place the settings do not name is not a place in the bar, and
the footer's own list is where an admin's places live.
A place is named by whoever named it last: the settings say "Task board" and an admin
says "Tasks", and both are the task board, so each place answers to every name it goes
by. The menu names only what is really known: the month the person joined, and their team
when the board knows them one — the same team the chat's note names, so the two cannot
disagree.
The counts are the board's and the cases app's own, read from the places the cards read
them: nothing is counted twice and no copy is kept. A place with nothing waiting says
nothing, and a board that cannot be read gives no number at all rather than a wrong one.

## The page's footer

`dashboard/templates/dashboard/_footer.html` is under every page, in `base.html`, so the
footer is the app's own chrome: what the page is, and the places it goes to. Its note says
what is brought together here (published cases, tasks and updates) and that private case records
stay in the cases app.

Its links are the nav places, the rows the nav bar shows: `dashboard/footer.py` reads them
and gives each an address a browser follows, so a path on this app becomes an address on
this app's own host. The shared post's page is read from other hosts, so the links there
are absolute. A place with no address is left out: an unset place means off, never an error.

Under the note are "About & contact" (`VOLKIT_ABOUT_URL`) and "Privacy" (`VOLKIT_PRIVACY_URL`),
each only while its setting holds an https address. They are the footer's alone, not the nav bar's.

Beside them a signed-in person gets "Had a problem? Tell us" (`VOLKIT_FEEDBACK_URL`, https): the
team's chat channel, or a form. A visitor who is not signed in does not. It opens a tab of its own,
the one footer link that does, so the page the person is stuck on stays open. The address is the
setting's as it is: nothing about the person or the page is added, and nothing is stored here.

Also in that group, first, a signed-in person gets "Your data" (the page at `/me/data/`), whatever the three settings hold, so the
group is there for them even with all unset. The address is built by `footer.data_url` the way the places are, on this app's own host,
and it stays in the tab. A visitor who is not signed in has no such link. The error and refused pages draw the footer too; `500.html`
stands on its own and has none.

## The grid

`dashboard/static/embed/grid.js` stays one file and one plain script: another app mounts the
grid with one script tag, and that URL is a published shape. It loads the parts in `grid/`,
ES modules reached only through it; a part is not a published link.
One part, one job: the element (`element.js`), the arrangement (`state.js`), the server
(`api.js`), the controls (`toolbar.js`, `add-menu.js`, `tabs.js`), the card's heading
(`card.js`), the line that says what was done to a card (`notice.js`), the watching (`watchers.js`), the DOM (`dom.js`), the styles (`styles.js`).
A part that does two jobs is two parts. The door's comment lists them and is kept true.
`grid/grid.css` sits beside the parts; the page links it. `styles.js` keeps a copy of the
layout rules for a page that loads only the script; a test holds the copy to the stylesheet.
The grid reads a person's arrangement and saves what the person did. It never rewrites it.
Beside each card's heading, and not in it, so a screen reader's list of headings holds the cards' names alone, is a move
button: its arrow keys move the card, saved the same way a drag is. The line of `notice.js` says what it did ("“Do this
next” moved right, past “Your certificates”."), that there is no card that way, or, on a plain press, to use an arrow key.
At 760 px and under the grid is one column in the page's own flow (`bg-narrow`): the page gives each card its height, so
nothing is measured and a phone is spared that work each time a card answers. Its places there are nobody's arrangement: a
choice made in it ("One at a time") saves the places that were saved before. A window that crosses that width is laid out anew.
A band card with no heading of its own gives its name in `data-title`.
Hiding a card (×) is said: `notice.js` draws one quiet line at the foot of the window, a `role="status"`,
that names the card and offers **Undo**; the first one also says where hidden cards wait ("Add a card").
Undo puts the card back where it was and is saved as any change is. The line leaves by itself
(`NOTICE_MS`), not from under a pointer or the keyboard, and when the person changes something else.
**Reset layout** asks first (`window.confirm`, in `toolbar.js`), whatever the arrangement is: declined, nothing
changes and nothing is saved; accepted, it is the default again, with its own Undo in the row of controls.

## The page coming in

The dashboard page is held behind a placeholder until its cards have answered, then the cards come in
together. The grid element says `data-state="pending"` from the page's first byte (`dashboard.html`) and
`ready` when the cards come in (`grid/element.js`, `arrive()`, `unveil()`) or when the grid could not load.
`grid/settle.js` says when: three calm frames in a row (no `aria-busy`, no undefined element) and the
fonts ready, or `SETTLE_MAX` (3.5 s), whichever is first. An undefined element of another app (it carries
`data-app`, or its card is marked `data-outside`) is waited for only `OUTSIDE_MAX` (0.25 s): a component file
that is missing or slow does not hold everybody's page. Its card is there with its name, and the line that
says it cannot be loaded holds its room, unseen, until `--theme-wait-app` (3 s) has passed; a component that
comes late takes that room. `grid/entrance.js` then brings the cards in, top
to bottom and left to right, `--theme-stagger` apart; a card below the fold comes in when it is scrolled to.

The hold is CSS only (`css/entrance.css`, "The page coming in"), and only for a page with scripting: the
sidebar, the grid, the tools, the tour button and the footer are `visibility: hidden` while the grid is
pending, and `.dash-boot` (one card beside three, bars and no words, `aria-hidden`) stands over the
columns. Both let go by the clock after `--theme-boot-limit` (6 s), whatever the script does, so a card that
never answers does not hold the page. On a phone the row of the grid's controls holds its room from the first
byte and "Your data" stands at the far end, so nothing in the heading moves when the controls and the tour's
button are made. With less motion asked for, the cards still appear after the same
hold and only the rise is left out. On paper no card waits: `grid.css` shows them all in print. The tokens are `--theme-duration-enter`, `--theme-stagger`,
`--theme-enter-distance`, `--theme-boot-limit` and `--theme-height-boot`.

**Coming back with Back.** A browser keeps the last pages whole and shows them again without asking the server. A page drawn
for somebody signed in loads `dashboard/static/session.js`: it hides the page as it is left, and when the browser brings it back it
asks `/api/me/viewer/` who is signed in. The same person gets the page as they left it, with what they typed. Anybody else, or no answer
in 5 seconds, and the page is read again. The Django admin's pages do not load it.

**The keyboard keeps its place.** A press that draws a card again, or closes a form or the tour, takes the
pressed control off the page. The card gives the keyboard to the same control, or to what took its place
(`next/focus.mjs` for the tasks, a few lines in each other card), unless the person has moved on;
`tests/browser/test_focus.py` holds it.

The page's head names every module the grid and "Do this next" need (`modulepreload` in `dashboard.html`), so they
load side by side and not one step after another. A new part is named there; a test follows the imports and says so.
The rules of a form (`schema.mjs`) are not named: they are fetched on the first save.

## The first days

A person in their first days sees the first cards of the home page, and the rest over time (`dashboard/newcomer.py`).
The first cards are the ones `dashboards/home.json` marks `newcomer`: Getting started, "Do this next", the certificates and the
cases, the ones the first walk of the tour names. `newcomer_w` is a card's width while its neighbour in the row is still to come. If they move the cards then, it is saved with its own width (`own_w`).
Under them one line (`.dash-more`, `dashboard.html`) says how many cards are to come and when, with "Show the other cards now".
The server decides at each opening, so a task finished now brings them at the next one, and the line says so.

A person is new while all of these hold: a real volunteer's account (not staff), a first sign-in less than `NEW_DAYS` (14) ago, no
finished task or board item, and no press on the button. So nobody who was here before loses a card, and a person who signs in
after a month away finds the whole page. The press is a plain form (`POST /me/cards/`, `newcomer.show_all`) and is the only
thing stored: `OnboardingState.all_cards_at`, set once, in the download of "Your data".

The server leaves the other cards out, so their components are not there and ask for nothing. The arrangement is only
read: a card the person has placed or hidden is always on the page, and saving an arrangement keeps the places of the cards that are
not there (`state.js`, `merge`). A dashboard whose file marks no card `newcomer` is the same for everybody.

## The page's columns

The dashboard page has two areas: the sidebar on the left, and the grid of cards beside
it. The sidebar is the page's own column (`css/layout.css`: `.dash-cols` and `.dash-side`),
not the grid's: a card the dashboard file marks `sidebar` goes there, it sticks to the top
of the column and stays in view while the page scrolls, and it is not a card of the grid —
the person cannot drag it about, and a card with nothing to show says so. Below the
width where the grid needs the whole page to hold its twelve columns, the sidebar sits
above the grid. The grid's own cards are placed by their width: the cards of the file are
packed left to right in the order they are written, twelve columns a row, and a person's
saved arrangement overrides that. A card may also say where it sits with `x` and `y`, and
then that is where it goes. On a narrow screen the grid is one column, and the cards come
in the order of the columns: the column on the left from the top, then the one beside it.

The headings go down one level at a time: the page's name is the `h1`, a band's name an `h2`, and
a card's title an `h3` inside a band and an `h2` on its own (`card.level`, set in `cards.py`; a
card's file writes `<h{{ card.level }}>`). What is grouped inside a card is one level further down.
There is one size for each role: a band's name is `--theme-size-section`, every card's title
`--theme-size-card-title` (one rule, at `.card-title` in `css/card.css`), and the name of a thing
in a card `--theme-size-body`, or `--theme-size-task-title` for a task.

Above the two areas is the page's heading row (`css/layout.css`: `.dash-head`): the
dashboard's name on the left and the grid's own controls on the right, in one row, and on
a narrow screen the controls wrap to a row of their own, still at the right. On a phone the
tour's button stands beside the name, above them. The page
marks the place for them with `data-grid-tools`, and the grid puts its row of controls
there when it finds one; without a place they stay at the top of the grid.

The cards line up with the page: the first card starts at the top of the sidebar and the last
column ends where the heading row ends. GridStack leaves half a gap around each card, so
`css/layout.css` lets the grid out by that half, read from the grid's own `--gs-item-margin-*`;
one column and one card at a time take no such room. Beside the rail the grid keeps the length
of a band's tick (`--theme-space-10`) at its left. The tick reaches from the rail to a band's
name, so it is placed only above 1100px (the theme gives the rail and its marks a clear colour today), where the rail is, and only for a name in the band's own
row: "Do this next" says its band's name inside the card and has none.

Getting started (`volkit.js` and `volkit.css`) is a list to read on the dashboard
(`data-mode="reference"`): each step carries a mark, a tick when it is done and an open ring
when it is not, with "Done:" or "To do:" for a screen reader; the mark is not a control. On a
narrow screen the list folds away (the `gs-toggle` button and `gs-open`): there the card stands
above everything else, and an open list pushes the rest of the page down. On a wide screen the
list stays open and the button is not there, until every step is done: then the list starts
folded at every width, and the button ("Show"/"Hide", `aria-expanded`) is there at every width.
The checklist on `/onboarding/` never folds by itself. Its steps have the same ring and tick, and there they are the
control: one checkbox from the plant on the tree to the step's words. The tree stands over the rows, so a leaf stays on a row
under the pointer. While the list is not finished the page's lede says what follows: "Tick all 4 and your dashboard opens."
A press on a row's free space ticks it; the step's name opens the guide.
Its ticks can be pressed close together: an answer changes no other step that was written since its press.
A box is never disabled while it is saved, so the keyboard stays on it, and a press meanwhile is sent after; after the last tick the keyboard
is on the congratulations.

## The guided tour

`dashboard/static/tour.js` is `<volkit-tour>`, on the home dashboard only: a "Take the tour" button in the
page's heading row, and a panel fixed at the foot of the page that walks the cards one at a time ("Step 2
of 6", Back, Next, Skip). It opens by itself once; `OnboardingState.tour_seen_at` (`GET`/`POST
/api/me/tour/`, no body, the first time is kept) says whether the person has seen it, so it does not
come back on another visit or device. Finishing the walk and skipping it count as seen. "Not now", on the
welcome, does not (the owner's call): nothing is written down, so the welcome comes back on the person's next
visit until they take the tour; for the rest of this visit it is put off in the tab's own `sessionStorage`
(key `volkit-tour-later`), and Escape on the welcome is "Not now". The button
always opens it. The walk that opens by itself is the short one: only the steps marked `first` in
`tour.js` (the tasks, the certificates, the cases), and the welcome says so; the button walks the whole
page. With none of those cards on the page the first walk is the whole one. A step names a card by its `data-card` id, and a card that is hidden or not on the page
is left out of the walk and the count. So is a card with nothing to show: one whose components on show
each hold only the kit's quiet line (one `<p class="<prefix>-empty">`, what `kit.empty` leaves). That is
asked once, when the walk starts; a card that is still coming (busy, or holding its placeholder) is kept.
A test holds the ids to `dashboards/home.json`.

Two things the page does not explain are said in the walk. The "Do this next" step says the card tells when
there is a limit on tasks in a day; it names no number, which is the admin's and may be none. The last step,
whichever card it is, adds a line that "One at a time", at the top of the page, shows one card at a time,
only while the grid offers that control; a test holds the name to the grid's own.

The walk ends where the work starts. With "Do this next" on the page and not hidden, the last
step's button is "Take your first task": it finishes the tour as "Done" does, then brings that card into
view and gives it the keyboard (no glide when less motion is asked for). Without that card it is "Done".
