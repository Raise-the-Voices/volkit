# VolKit: technical reference

The Raise the Voices volunteer dashboard: one page, what is next for me.

| Card | Reads | Off when |
|---|---|---|
| Getting started | the person's own onboarding list (`dashboard/onboarding.json`), their ticks, the certificate's state | never |
| Do this next | the task board's open tasks and user stories from the listed Taiga projects (narrowed by `VOLKIT_TASK_BOARD_TAG` when it is set), and this app's own tasks; the two lists are kept apart | the board's list is empty when `VOLKIT_TASK_BOARD_PROJECT` is unset, or when the listed projects hold nothing open (or nothing with the tag, when one is set) |
| Cases that need a voice | the cases waiting for a report, from the cases app's attention endpoint, six at a time with Previous and Next; the name as the case publishes it, a disclosed location, the case's own page | `VOLKIT_CASES_URL` unset |
| Certificate requests waiting | the count of open `CertificateRequest` rows, read for staff (`is_staff`) only, with a link to `/certificates/requests/`; in the row at the top of the home page, not a card | the person is not staff (the row is not in their page) |
| Upcoming events | this app's own events table: the ones of today and after (an event stays through its own day, by the server's date, UTC), soonest first, five on show and up to twenty behind "Read more"; where it is (an address, or an https link shown as "Join the event"); a new name or time moves the steps' titles and days; the speaker's fundraiser link is shown, never collected. An editor makes an event's five steps (tasks that point at the event) with one press; the fifth, "Write about the speaker", links to Ghost's new-post page and is left out while `VOLKIT_GHOST_URL` is unset (and a step with no link is left out of `/api/tasks/` too, except for whoever holds or finished it); each event in `/api/events/` carries `can_make_steps`, true while a step the event would offer has no row, and the editor's button shows only then; a volunteer finishes them with the task claim and complete | never (with no event to come the card says so) |
| Your articles | the person's own posts in Ghost (Admin API, matched by the verified sign-in email, never cached): title, state (Draft, Scheduled, Published), time of the last change, a link to Ghost's editor, and for a published post its public address. Drafts first, then scheduled, then published. Nothing is copied; editing happens in Ghost | `VOLKIT_GHOST_URL` or `VOLKIT_GHOST_ADMIN_KEY` unset, Ghost down, the email not verified, or no posts (the whole card leaves the page) |
| Posts you can share | this app's own posts: who they are from, the facts they hold, where they point, and the page each one has of its own | never (the card is empty when there is no post to share) |

Not built yet: filling the events from Mobilize and Google Calendar (push and pull), Learning,
My impact (no source of record chosen).

Deploy: `deploy/ansible/` (see the playbook header and `example-vars.yml`).

How it grows, and what is ready to build: [docs/evolving-volkit.md](docs/evolving-volkit.md). Brief for helping volunteers reach their goals: [docs/volunteer-goals-brief.md](docs/volunteer-goals-brief.md).

A dashboard app: where people land. Sign-in, a nav bar, and dashboards of web components
from other apps, each person arranging their own. Made from [Cooperation-org/baobab](https://github.com/Cooperation-org/baobab); its rules are
[CONTRACT.md](https://github.com/Cooperation-org/baobab/blob/main/CONTRACT.md).

## Run it

```
uv venv && uv pip install -r requirements.txt
cp .env.example .env          # then fill in DATABASE_URL and the OIDC client
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py runserver 8099
.venv/bin/pytest
```

Production: `gunicorn config.wsgi:application`, after `manage.py collectstatic`.
Locally without an OIDC client: sign in at `/admin/` as the superuser, then open `/`.

The cache is the process's own memory by default, which is fine for one process and for
the tests. `VOLKIT_REDIS_URL` points it at Redis instead: two workers then share one
cache, so the task board is read once and not once per worker. Unset: each worker keeps
its own.

Each worker keeps its connection to the database for a minute between requests (`CONN_MAX_AGE` in
`config/settings.py`) and asks whether it still answers before it uses it, so a restarted database
fails no page. That is one connection open for each worker, at most. `?conn_max_age=0` at the end of
`DATABASE_URL` turns it off.

## Sign-in (LinkedTrust)

1. Register a client, one per app. The LinkedTrust admin runs, in `trust_claim_backend`:
   ```
   npx ts-node scripts/register-oidc-client.ts --name "VolKit" \
     --redirect https://<this app's host>/auth/linkedtrust/callback
   ```
   Add a second `--redirect` for `http://localhost:8099/auth/linkedtrust/callback` to sign in locally (the port
   you run the server on, and open the site as `localhost`).
2. Put the printed `client_id` and `client_secret` (shown once) in `.env` as
   `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET`.

Endpoints, scopes and the flow: `trust_claim_backend/docs/sso-integration.md`.

Signing out ends the session here and not the one at LinkedTrust, so the sign-in page then says so and
links to LinkedTrust. An account whose **Active** box is unticked in the admin is not signed in: the person
is told that it is switched off, and no sign-in is recorded.

A person who changed their email at LinkedTrust, and verified it, gets the new one here at the next sign-in, and
the username made from the old one changes with it. Only an account with a password keeps its username. The old address
is taken out of the admin's history then, because a later deletion could not find it.

## Publishing on LinkedTrust

When staff issue a certificate request with no link, VolKit can publish one public claim on
LinkedTrust ("Raise the Voices says this person reached Gold level") and keep its public page as
the link. It needs a LinkedTrust client for this app (client id and secret, written out by
LinkedTrust) and three settings; all three set is on, any unset is off and staff paste a link
as before.

| Setting | What |
|---|---|
| `VOLKIT_LINKEDTRUST_CLIENT_ID`, `VOLKIT_LINKEDTRUST_CLIENT_SECRET` | The client's id and secret, sent as `x-lt-client-id` and `x-lt-client-secret` |
| `VOLKIT_LINKEDTRUST_URL` | LinkedTrust's address. Unset: `OIDC_ISSUER` |

The claim is public: it holds the person's LinkedTrust ID (the sign-in's `sub`, a number),
the level or certificate, the date and the organization. No name, no email. A person with no
LinkedTrust sign-in cannot be published; the link is pasted.

The same client withdraws a claim (`DELETE /api/claims/<id>`) when a superuser deletes the account of a person who chose that on /me/data/. See "Your data" in docs/cards.md.

## What it serves

| Path | What |
|---|---|
| `/` | Signed out: what the page is, the sign-in button, and "New here? Start here": the account a person signs in with, and the onboarding guide (its address is the onboarding list's own, `navtools.guide_url()`; none, no link). Signed in: the `home` dashboard |
| `/d/<dashboard>/` | Another dashboard |
| `/onboarding/` | The steps of getting started, on a page of their own |
| `/amplify/<id>/` | One post's own page: public, and the link a volunteer shares |
| `/robots.txt` | What a robot may read: the front page and the shared posts, nothing else. Every page but the front page also says `noindex` |
| `/me/data/` | Your data (anyone signed in): what is kept about the person, the download, and the request to delete the account. POST `action=request` (with `confirm=on`, and `withdraw=on` to have public LinkedTrust certificates withdrawn first) or `action=cancel`; both act on the signed-in person only |
| `/me/data/download/` | GET the person's own data as a JSON attachment (`my-data-<date>.json`, `Cache-Control: no-store`); a page view, no CORS header |
| `/people/deletions/` | The superuser's list of requested account deletions, oldest first; `?confirm=<id>` asks before one is deleted; POST `request_id` deletes it (superusers only) |
| `/tasks/completions/` | The staff's list of finished tasks: who did what and when, and the way to take a task off the board (staff only). 50 a page (`?page=N`), newest first |
| `/people/progress/` | The staff's volunteer numbers: signed in, took a first task, finished one, came back after 30 days, and people added who never signed in. `?group=` lists the people behind a number (`signed-in`, `first-task`, `finished`, `returned`, `never-signed-in`) or those who need a follow-up (`not-started`, the default, and `stopped`): name, email and dates, 50 a page (`?page=N`), newest first (staff only) |
| `/certificates/requests/` | The staff's list of certificate requests: who asked, for which level, the tasks they finished, and the link to issue with (staff only). 50 a page (`?page=N`), what waits first |
| `/auth/login/?next=` | Sign in; `next` may be a path here or a URL on an origin in `EMBED_ORIGINS`; anything else goes to `/`. A failed sign-in keeps it for the next try. It goes straight on to LinkedTrust, except after a failed sign-in (`?error=`) and after Sign out (`?signed_out=1`, where the nav bar lands): then it is a page with a button, until somebody signs in |
| `/static/embed/nav.js` | `<site-nav data-up="<this app>">`: the nav bar, for any other app to mount so everything looks like one place |
| `/static/embed/theme.css` | The `--theme-*` variables |
| `/static/embed/grid.js` | `<dashboard-grid>`, the arrangeable dashboard |
| `/api/nav/` | The nav bar's facts: `site`, `places`, `me` (with `data_url`: the address of `/me/data/`, and `links`: the staff pages a person may open, and `points`: the sum of what the tasks they finished were worth, and `unread`: how many of the bell's notifications are new), `login_url`, `tools` |
| `/api/me/notifications/` | GET the person's own notifications, newest first, at most 20: `{unread, entries: [{id, kind, title, detail, url, at, due, unread}]}`. `at` is when it became true (for an event, 24 hours before it starts, or when it was last changed if that is later); `due` is when the thing it reminds of happens (an event's start, a claim's end) and `null` for a certificate. Worked out from existing rows on each read; writes nothing, calls no other system. `kind` is `certificate-issued`, `certificate-rejected`, `claim-ending`, `board-claim-ending` or `event-soon`; `url` is absolute |
| `/api/me/notifications/seen/` | POST with `X-Embed: 1`, no body: the person opened the bell; the time is kept (`OnboardingState.notifications_seen_at`) and `{unread: 0}` answered |
| `/api/logout/` | POST with `X-Embed: 1`: sign out, from the nav on any page |
| `/api/me/viewer/` | GET `{"viewer": <account number>}`, `null` when signed out: what a page brought back by Back compares itself with (`static/session.js`). Public, never cached |
| `/api/me/layouts/<dashboard>/` | GET, PUT, DELETE the person's arrangement |
| `/api/me/onboarding/` | GET, POST the person's own onboarding: the list, their ticks, the certificate's state |
| `/api/articles/team/`, `/api/articles/mine/` | The Ghost cards' data, for anyone signed in. `mine` rows are `title`, `status`, `label`, `updated_at`, `edit_url`, and `url` on a published post |
| `/api/tasks/` | GET the tasks on offer (each carries `points`, what finishing it is worth, `good_first`, the editor's mark that it is a place to begin (a reader who has finished nothing gets those first), `claim_limited`, false for an event's step, `open_to_all`, true for a task with as many places as a task can have (its count of places is not shown), and `step_link`, `{url, label}` for an event's step that has a link to give and `null` otherwise); the answer also carries `claim_limit` (`per_day`, 0 for none; `can_claim`; `reason`, the sentence a refused claim gives, empty while another task can be taken); POST a new one (an editor only; `points` 1 to 100, 1 by default) |
| `/api/board-claims/` | POST `{id}` takes a board row (`board:<project>:<task\|story>:<number>`); 409 names the holder (their full name, or empty: never an email) |
| `/api/board-claims/<id>/done/` | POST: "I finished it"; 200 only when the board shows the item closed, 409 while it is open, 503 when the board cannot be read |
| `/api/board-claims/<id>/` | DELETE lets go of an unfinished claim |
| `/api/members/` | POST a person onto the task board's team by email (an editor only) |
| `/api/tasks/<id>/` | GET, PUT, DELETE one task (an editor writes; `points` is set here too). DELETE archives a task that has a claim (`200 {"archived": true}`) and deletes one nobody took (204); an archived task is read only by those who hold a claim on it. A row carries a `version`; a PUT sent with one the row no longer has is a 409 and writes nothing (so two editors never wipe each other's words). The same holds for an event and for a post |
| `/api/tasks/<id>/claim/` | POST that this person took the task on (409 when every place is taken); DELETE that they let it go (409 once their claim is done) |
| `/api/certificates/requests/<id>/reject/` | POST: staff turn an open request down, with a required reason |
| `/api/me/certificates/` | GET the person's certificates: the onboarding one, then one row for each offered certificate (`in_progress`, `ready`, `requested`, `issued`). A certificate with levels adds `level` (the highest unlocked), `level_label`, `next_level`, `history` and `levels` to its row, and its `progress` and `target` are points counted toward `next_level`, the first level above the highest one held (never one below it). The card's badge beside the name is the highest level the team has issued, and nothing before. `levels` is always three entries in order, `{level, level_label, points, state}` with `state` `locked`, `ready`, `requested` or `issued` (an issued one adds `issued_at` and `link`); the row's `state` is `ready` if any level is ready (its `note` names every level that can be asked for), else `requested`, else `issued`, else `in_progress`. An issued level never goes away; an open ask follows the points, and a level that is `locked` again with its ask still open adds `asked: true`, so the card can say the ask is kept. The answer has one more top-level key, `linkedtrust` (bool): whether issuing here also publishes a claim on LinkedTrust |
| `/api/me/certificates/<slug>/request/` | POST that the person asks for a certificate, no body; 409 below the number of tasks it takes or if they asked before. With levels each level is asked on its own: an optional body `{"level": "silver"\|"gold"\|"platinum"}` (400 for anything else; 409 if the points do not reach it or it was asked for). With no body the server picks the highest level the points reach: 409 below Silver or if that level was asked for |
| `/api/certificates/requests/<id>/issue/` | POST the link to the certificate (http or https): the staff issue a request (staff only; 409 once issued). `link` is optional when LinkedTrust is set up: with none, one public claim is published there and its page is the link (502 and nothing issued when that fails). The answer adds `linkedtrust` (bool). A given link publishes nothing |
| `/api/tasks/<id>/complete/` | POST that the holder marked their own claim as done (the task's points are credited to that claim); DELETE that they take it back (that holder only; the claim stays) |
| `/api/asks/<id>/share/` | POST that this person put the ask to its company (pressed to post, or copied the words). Listed in their activity |
| `/api/amplify/` | GET the posts to share: the hand-written ones and the site's latest from Ghost, newest first, ten at most, each with a `source` (`hand` or `ghost`); POST a new hand post (an editor only) |
| `/api/amplify/<id>/` | GET, PUT, DELETE one post (an editor writes) |
| `/api/amplify/<id>/share/` | POST that this person shared the post |
| `/api/amplify/ghost:<ghost id>/share/` | POST that this person shared a post of the site's; the id must be in the current read of Ghost, else 404 |
| `/api/asks/` | GET the asks to put to a company; POST a new one (an editor only) |
| `/api/asks/<id>/` | GET, PUT, DELETE one ask (an editor writes). DELETE takes an ask that a volunteer wrote words for, or put to the company, off the board (`200 {"archived": true}`) and deletes one nobody used (204) |
| `/api/asks/<id>/draft/` | GET, POST, DELETE this person's own words for the ask |
| `/static/embed/volkit.js` | `<volkit-team-articles>`, `<volkit-my-articles>`, `<volkit-getting-started>` |
| `/static/embed/volkit.css` | The styles of those cards; `volkit.js` brings them with it |

## Do this next

A card of the grid, at the left of the top row beside the sidebar with Getting started,
says what a volunteer can do next. It holds two lists, and they are kept apart.

**"From the task board"** is the work a volunteer is given. The task board is Taiga: it
holds the record, and VolKit reads it and shows what it says. The read is a read and
nothing else — VolKit never writes to the board, sends no credentials on it and keeps no
copy of its own beyond one row per claim (who took the item, its id and title, and when
they finished it and for how many points). A row from the board has no page of VolKit's and
the work is done on the board. A volunteer can claim a row here and press "I finished it";
the points are awarded only after VolKit reads that item from the board and finds it
closed, and a board that cannot be read awards nothing. A finished claim is never undone.
The board lists open items only, so once the holder closes the item on the board it leaves the
list. The holder's own unfinished claims whose item is not in the list still come back in
`board_tasks` (before the listed rows, with `not_listed: true`, so the row that waits for the person is never behind "Read more"), so "I finished it" can still be
pressed; nobody else's claim and no finished claim gets such a row.

How it is read:

- **The projects.** `VOLKIT_TASK_BOARD_PROJECT` is a comma-separated list, each entry an id or
  a slug (`6,8,10`, `sudan,speaker-series`); spaces and empty entries are ignored, and one
  value is a list of one. Only these projects are read, each on its own:
  `GET {VOLKIT_TASK_BOARD_URL}/api/v1/tasks?project=<id>` (with `&tags=<tag>` when a tag is set) and the same on
  `/api/v1/userstories`, following `X-Pagination-Next`. The board ignores a list of
  projects, so VolKit never sends one, and it checks every row it gets back: the row must
  belong to the project that was asked for, carry the tag when one is set, and not be closed,
  or it is left out.
- **A slug** is looked up once, `GET {VOLKIT_TASK_BOARD_URL}/api/v1/projects/by_slug?slug=…`
  (the board answers a task list given a slug with an error), and its id is kept for an hour.
  A lookup that failed is not kept.
- **The tag is optional.** `VOLKIT_TASK_BOARD_TAG` is empty by default, and then there is no
  filter on tags: every open task and story of the listed projects is shown, and the list of
  projects decides who the work is for. Set, it narrows further: it is sent as `tags=<tag>`
  and checked on every row, case-insensitively, and an item without it is never shown.
- **Open work only.** A row whose status is closed is left out. A row that someone holds
  shows their name.
- **The smallest unit.** A story with at least one open task (that carries the tag, when one is
  set) is replaced by those tasks, each carrying the story's title; a story with none is shown itself, so
  a story and its tasks are never shown, or counted in the nav bar, twice. A row says if it
  is a `task` or a `story` and which project it is on.
- **The words.** A row's description is read from the item itself, for at most 30 rows a
  read, the newest change first; a row past the cap, or whose description cannot be read, is
  shown with none. Descriptions are never written to the log. An item's words are held for an hour at
  most and read again as soon as its `modified_date` changes; they are shown only on a row the board
  lists, so an item taken off the list is gone with the next read, words and all.
- **Failure.** Each project is read whole or not at all, and one that fails (an error, a
  timeout, an unreadable answer) is logged and left out; the others still show. If every
  project fails there are no board rows. The board unset, down or slow is never an error here.
- **Time.** The page asks for the board up to three times (the page, the nav bar and the
  card), so one read has 8 seconds in all (`READ_BUDGET`), slug lookups and descriptions
  included, and no request waits longer than 5 or than what is left. When the time runs out
  the projects not yet read are skipped, the descriptions not yet read are left empty, and
  the answer is incomplete.
- **The cache.** A complete answer is kept for a minute, under the sorted project ids and
  the tag. An incomplete answer, or an empty one because the board failed, is kept for 15
  seconds (`INCOMPLETE_SECONDS`), under the projects as they are written in the setting and
  the tag, so a slug that could not be resolved is not asked about again at once. A hit asks
  the board nothing. After 15 seconds the board is asked again, and a complete answer
  replaces the incomplete one.
- **The link.** The board's front end has no page of its own for a task, and opens a story
  only for the project the viewer has chosen, not the one in the link. So a row carries no
  link today (`ITEM_PAGES` in `dashboard/board.py` is where a real path goes).

A row's id is `board:<project slug>:<kind>:<number>`; it is this app's own and is not a link.
Tasks and stories are numbered apart on the board, so the kind is in it.

**"Added here"** is VolKit's own list: the extra, urgent task the board does not carry.
An editor (the staff of this app) writes it in the page itself; a volunteer reads it,
claims a task, marks it done, and lets it go until it is done. A task has a **capacity**, the
number of people who can take it, set by the editor (1 to 500, 1 by default). With 1, the task is held by
one person at a time and everyone sees who holds it. With more, each person takes it with a claim of
their own, finishes it and takes the finish back for themselves, and everybody sees only counts
("3 of 5 taken", "2 done"), never names; when every place is taken the button says "Full" and the
task stays on the list. The capacity cannot be set below the number of people who already hold the
task. A task has **points** (1 to 100, 1 by default), set by the editor beside the capacity. Each person who
finishes it is credited its points at that moment; a later change of the task's points does not change
what was credited, and taking the finish back removes it. The nav bar shows a person's total, and reads it again
when a task is finished or a finish taken back on the page.
A task that is done stays done: with one place everyone sees it is done and who did it, and
it cannot be let go.

A task has a **deadline** (`due_on`), required whenever a task is written or changed (the form,
the API and the admin) and never in the past on a new or changed date, by the server's own date;
saving a task with the date it already has is allowed. A task written before deadlines has no date
and draws nothing, but asks for one the next time it is saved. Claiming, finishing, undoing and
letting go do not need a date. A task past its day is only labelled: it shows "Due 14 Jan 2027"
and "Overdue", and stays on the list, open and claimable, in the same order. Overdue means past
its day and not finished by the reader (with one place, not finished by anyone); the server works
it out. The holder can take back a done they marked by mistake. Open tasks come first, done ones after, and among the open ones the tasks the reader holds and has not finished are first. The newest
task is first, unless the editor has given an order.

The list shows one task to begin with, so a long list does not stretch the page down.
"Read more (N more)" opens the rest and "Show fewer" closes it again. A task the reader holds
and has not finished is always on show, never behind the button, in both lists.

The card brings its own section (`"section": "dashboard/next.html"` in the dashboard file),
so it can have a heading of its own and the editor's button in the same row.

The help line at the bottom names who to ask and links the team chat:
`VOLKIT_HELP_NAME` and `VOLKIT_TEAM_CHAT_URL`. Unset: no help line.

## Amplify

A card of the grid, on a row of its own: the posts a volunteer can share. It shows who a post is
from, the facts it holds and where it points — and nothing else. The words are the
volunteer's: no post here is written for them to copy and paste. The footer says so:
"You get the link and the facts. The words are yours — nothing here is written for you to
post."

Each post has the share buttons a person wants: Share… (the phone's own share sheet, and
the clipboard where there is none), Bluesky, X, LinkedIn, WhatsApp and Copy link. The buttons carry
the post's own page — `/amplify/<id>/` — and not words. That page is public, and it is a
real one: the facts, where the post points, and the Open Graph tags a link preview needs,
so a post sent on WhatsApp or Bluesky arrives with a proper preview. The address is worked
out from the request, so it is right on whatever host the app is answered on.

Sharing is written down, one person at a time: a post this person has shared says "Shared"
beside it (for a Ghost post the record is its id and nothing else). Nobody else sees that, and nobody else can take it away.

Three posts are on show to begin with, so a long list does not stretch the page down.
"Read more (N more)" opens the rest and "Show fewer" closes it again.

The list is one list of two sources, newest first, ten at most, and each post says which
in a quiet tag: "By hand" or "Ghost". The hand posts are this app's own: an editor (the
staff of this app) writes them, in the page itself or in the admin. The others are the
site's latest public posts, read from Ghost with the Content API
(`VOLKIT_GHOST_URL`, `VOLKIT_GHOST_CONTENT_KEY`). Ghost is read only and nothing is
copied: a post is shown while the five-minute read holds it. A Ghost post is from "Raise
the Voices"; its words are Ghost's own excerpt (cut to 300 characters), its facts the day
it was published and up to three tags, and every share button carries Ghost's own address
for it, not a page of this app. Ghost unset, down or slow: the hand posts still show. One
Ghost post that cannot be read is left out and the others stay. A
post that is not offered is not on the board. Deleting a post in the page takes it off the board
and keeps the row. A shared link to a post that is off (410) or removed (404) opens a page that
says it is no longer offered and shows nothing of the post. The count beside the card's title says how many are
waiting.

The card brings its own section (`"section": "dashboard/amplify.html"` in the dashboard
file), so it has a heading of its own and the editor's button in the same row.

## Ask a company to help

A card inside the Amplify section, under the posts: the asks a volunteer can put to a
company. An ask holds the company, the facts, and a quote that is a starting point.

The editor also writes three optional fields, all blank for an older ask: `region` (where the
company operates), `reason` (why we ask it, up to 300 characters) and `facts_checked_on` (a
date, not in the future). The card shows the region under the company's name, the date as
"Facts checked <date>", and the ask's `link` as "Source". The reason is context for the
volunteer, set apart above the quote: it is never words to post, and the two share buttons
never carry it, the region or the source. A field that is empty draws nothing.

The quote is a starting point, not words to paste. The volunteer changes it in their own
words, and the two buttons — "Post to Bluesky" and "Post to X" — carry what they wrote.
Before they have written anything, they carry the editor's quote.

"Edit the draft" opens the editor in the place of the quote, in the card: a box to write
in, with Save and Cancel under it. What the volunteer writes is theirs alone: it is kept
for them, no other volunteer or editor sees it, and it never changes the ask other volunteers read. It
survives a reload.

The list is this app's own, and the editor (the staff of this app) writes the asks in the
admin. A volunteer reads them. There is no button to add an ask on the page. An ask that
is not offered is not on the board, and with no ask at all the card stays and says so.

## Cases that need a voice

A card of the grid, in the top row beside "Do this next": the cases that are waiting for
a report, and what a volunteer can do about each one. It shows the name, the status and
where the case is, how long ago it was last reported on, and the one thing a volunteer can
do: "Search for news". The name goes to the case's own page in the cases app, and so does
"Search for news", in a new tab: that page is where a report is added. Under the list one
link, "How to search and report", goes to the volunteer guide, whose address this app's own
backend holds; with no guide it is left out.

The rows come from the cases app, which keeps the records and decides what may be shown:
the name at the level the case publishes it (a case whose level is blank publishes the
full name, as the public case page does), a disclosed location, no location where the case
withholds one. VolKit copies nothing and masks nothing twice — the row is built key by key, so a field the cases
app sends that is not one of the seven is dropped. The read is `GET /api/persons/attention/`
on the cases app, named by `VOLKIT_CASES_URL`; unset, the card says it is not set up; unreachable, slow or answering something unreadable,
`/api/cases/` answers 503 and the card says the cases cannot be loaded. It never reads as an empty list.

The list shows six cases at a time, with "Previous", the range ("7–12 of 165") and "Next"
under it, right under the last row; the pager moves a little when pages differ in height. The page the person is on is kept in
memory only, so a reload starts at the first page. With six cases or fewer there is no pager.

With more than six cases a search box stands above the list. It searches the loaded cases in the
browser, by name, status, place and the place's country; it sends no request and keeps the term nowhere.

The staleness steps — 30 days without a report is stale, 90 is urgent — are the cases
app's own, so the card and the app that holds the case say the same thing about it.

The card brings its own section (`"section": "dashboard/cases.html"` in the dashboard
file), so it has a heading of its own, a line under it and a note under the list.

## What happened

A card of the grid, under both columns: what is new, and what the signed-in person has
done. Two columns in it — **News** and **Your activity** — and each stays when it
has nothing to show, with its heading and one quiet line.

The entries are grouped by when they happened: Today, Yesterday, This week, Earlier, with
the time a person reads best ("2h", "5h", "Tue", "24 Jul"). The newest is first.

"Your activity" is this app's own record of what this person has done: the tasks they
claimed, the posts they shared, the onboarding steps they ticked. Their own, and nobody
else's.

The two columns draw their rows differently. A news row is the dot that says what it is,
what it says, and the time at the end. A row of the person's own list is the date on the
left, what they did in the middle, and the kind of thing it was on the right ("Claimed a
task", "Shared a post"). The dates line up down the column.

The kind of thing is a fact about the kind, so the server sends it: every entry carries a
`label`, and the row shows it as quiet grey text. A kind with no label draws no badge and
leaves no gap. Another app's entries bring their own labels.

"News" is what is new: this app's own site posts, from Ghost, and the other apps' own
components. Each of those components reads its own backend and says what it found on an
event on the page; the browser puts the lists together. No app's backend calls another's:
VolKit never asks the cases app what it has, and the cases app never asks VolKit.

Ghost unset (`/api/news/` 404) and Ghost down (503) each leave the column in place, saying which.

The whole feed has a page of its own, `/d/activity/`, and "See everything →" points at it.

## Add people (admins)

An admin opens **Add people** from the account menu ("For editors"), the home page's strip, the row of staff pages on every staff page, or the **Your team** card (`/people/`), types emails (one per line), ticks
**Make them admins** for people who should add others too (only a superuser has that box; other staff add volunteers), and presses **Add**. Each email then gets:

- **This app** (the page calls it by `SITE_NAME`): an account; an admin is staff here. It has no name until the person signs in: then an
  account with no name takes the one LinkedTrust gives (never an email address, and a name that is
  there is never changed). Until then other volunteers read "another volunteer".
- **CRM (Elm)**: an internal user in the Odoo database Elm reads, who sees every lead. An admin can add users there too.
- **Task board (Taiga)**: a member of the project; an admin is a project admin.

The page says what happened in each place, per person, and under each person VolKit could
add it shows a message to copy: what VolKit is, the start link and the exact email to sign
in with (no email is sent from here). They open the link, sign in with LinkedTrust using
that exact email (another email makes a separate account that does not see their team or
tasks), and start. The page has a link back to the dashboard, and the **Your team** card
shows an **Add people** link to it for editors. A place whose settings are unset is
skipped; a place that is down is named on the page and the others still happen. Adding the
same email again changes nothing that is already right. Up to 50 addresses at a time.

One press takes at most about 20 seconds. When the CRM or the board is slow and there is no time
for everyone, the page says how many people are not added yet and leaves exactly their addresses
in the box: press **Add** again. A place that is down is waited for once, and every person's line
says it failed there.

Emails in `VOLKIT_ADMIN_EMAILS` are admins here from their first sign-in with that email, verified.
An email taken out of the setting stops being an admin at the person's next sign-in, or at once with
`manage.py sync_admins` (run it after the setting changes; it says how many people stopped being
admins). An empty setting takes out everyone it named.
Only what the setting gave is taken away: a superuser, and anyone made an admin on **Add people**, by `add_people --admin` or in the Django admin before the setting named them, stays one.
Making someone an admin on **Add people** also keeps them one when the setting stops naming them;
saving them as staff in the Django admin does not. This is for VolKit only: the CRM and the board are not changed.

People who were already admins when this was added have no mark saying where it came from, so they
are left alone: to take admin from one of them, untick **Staff status** in the Django admin.

From a shell on the
server: `manage.py add_people a@example.org --admin`. The command also takes `--dry-run`
(say what would happen, change nothing), `--no-crm` and `--no-board`.

## Long news and activity lists

Each group (Today, Yesterday, This week, Earlier) shows six, and "Read more" opens the rest.
`/d/activity/` shows every entry, up to 100 a list.

## What a search engine and a link preview read

`base.html` gives every page a description, the Open Graph title, description and site name, and
the leaf as its icon (`static/favicon.svg`, its colours copied from `theme.css`). A page is
`noindex` unless it empties the `robots` block: only the front page does. A shared post
(`/amplify/<id>/`) may name a person, so it is kept out of search; `robots.txt` still lets it be read, for the
previews of the places it is shared to, and so the `noindex` on it is seen. A page
with a preview of its own replaces the `about` block whole, as `amplify_post.html` does.

## Why something is missing

An address with nothing at it answers with the site's own page (`404.html`), and a failure with
one that needs neither the database nor a context (`500.html`); both lead back to the home page.
An address under `/api/` keeps its JSON, or Django's short answer (`dashboard/errors.py`).

Nothing goes without a word. `GET /api/team/` adds `unverified` (the team is found by email, and
it is not verified, so it is not looked up) and `add_closed` (an editor, but adding is not set
up); the card says each. The nav names no team on an unverified email. `/api/articles/mine/`
answers 403 for an unverified email, and the card says to verify it; when Ghost does not answer it says 503, and for
the next 30 seconds without asking Ghost. Case news says
when the person is signed out of Cases, when it cannot be read, and when Cases is not set up.

## Add a member to the team (editors)

An editor on the **Your team** card presses **Add a member**, types an email address — and a
name if they have one — and presses **Add them**. The person is on the team at
once: the card repaints from the board's own answer. The card adds volunteers only: they
get the role in `VOLKIT_TASK_BOARD_ROLE`, and nothing the editor or the browser sends can
change that. Only a superuser can make an admin, from the **Add people** page or the Django admin.

The person also gets an account here, so they can sign in and start — the same account the
**Add people** page makes, made in one place (`dashboard.people.ensure_account`). The card
says so, and if the account could not be made, it says that too. No CRM user is made from
the card: the CRM is added from the **Add people** page.

The board is Taiga, and it keeps the record: this app asks the board to write the
membership and shows the roster the board answers with. Nothing is copied here.

The write is `POST {VOLKIT_TASK_BOARD_URL}/api/v1/team/members` with the body
`{email, name?, role}`, where `role` is always `VOLKIT_TASK_BOARD_ROLE`, and the shared secret in the `X-Volkit-Token` header. The secret
is `VOLKIT_TASK_BOARD_TOKEN` here, and `TAIGA_TEAM_WRITE_TOKEN` on Taiga's side; the two
must be the same string. Unset (the board, the secret or the role), nobody may be added and the card's button does not appear.

### The board's two secrets

The task board is reached in two ways, and each has its own secret:

| Setting | What it is | What it writes |
|---|---|---|
| `VOLKIT_TASK_BOARD_AUTH` | An `Authorization` header for a project admin on the board's own API | The membership itself, straight to Taiga (`POST /api/v1/memberships`). Used by the **Add people** page. |
| `VOLKIT_TASK_BOARD_TOKEN` | A shared secret sent as `X-Volkit-Token` | Nothing here: the board does the writing (`POST /api/v1/team/members`). Used by the **Your team** card. |

Neither is sent on the read behind "Do this next".

**Add people** adds a member to one project of the board, `VOLKIT_TASK_BOARD_MEMBERS_PROJECT`
(an id or a slug). Unset, it is the project in `VOLKIT_TASK_BOARD_PROJECT` when that holds
exactly one, so a deployment that shows one project is unchanged; when it holds several,
nobody is added to the board. The **Your team** card names no project: the board decides it.

They are different things and both are wanted. Unsetting one does not unset the other.

`VOLKIT_TASK_BOARD_ROLE` is the role a new member gets, from the **Add people** page and from
the **Your team** card. The board gives a blank role the project's admin role, so the card
never sends a blank one: with the setting unset the card cannot add anyone. (The **Add people**
page, unset, takes the first role the board lists.) A role the project does not have is
refused by the board, and the board's own message is shown.

The board down, slow, or answering something unreadable means nobody was added, and the
card says so. The board's answer is the fresh roster, so the card never shows a list that
has gone stale.

## Nav

The bar is one row: the site's name on the left, the places a volunteer goes to in the
middle, and the person who is signed in on the right. The name of the person opens a menu
with what is known of them and Sign out.

On a narrow screen the places would not fit in one row with the name and the account, so
they go behind a "Menu" button and open under the bar. The row stays one row.

A place is a pill that says its name and where it goes. The page you are on has a ground
of its own, and a place on another site has an arrow. Nothing else is drawn in front of
a place.

Places are rows under Nav places in the admin: a label and a URL, which may be this app,
another app, or an existing system (Taiga, the CRM).

A fresh deploy gets its places from `deploy/seed.json`. Rows that exist are never changed.
An address is one link, however many times it is named: where a place under Nav places
names an address the settings already name, the place's own label is the one shown and
the address keeps its place in the row. A seeded place the settings name takes the
address the setting gives it, so a development seed points at the development places
and a deployment at the live ones.

`GET /api/nav/` gives the bar its facts: `site`, `places`, `me`, `login_url` and `tools`. `me.data_url` is the absolute address of the person's "Your data" page; the account menu draws it above Sign out, outside "For editors", and draws no link when the key is missing. `me.links` is a list of `{label, url, count?}` for the account menu's "For editors" group: empty for a volunteer; for staff, the pages of `dashboard/staffpages.py` in its order (Volunteer numbers, Finished tasks, Certificate requests with `count` for the open ones, Add people, and Account deletions for a superuser only), then the Django admin for a superuser or someone with a `dashboard` permission.
`me` holds the person's name and, for a volunteer, the month they joined and their team
when the board knows them one.

The people who help run the site see one compact row at the top of the home page: "You help run this
site", the certificate requests that wait (`is_staff`), and "Open the control dashboard" to `/admin/`
(`is_superuser`). Nobody else has it in their page.

The bar is one row: the site's name on the left, the places a volunteer goes to in the
middle, and the person on the right. A place is words on the bar's own ground — its name
and a note beside it, with no box, no fill, no icon and no arrow.

The places come from settings, so nothing is written down twice:

| Tool | Kind | From | Left out when |
|---|---|---|---|
| Task board | board | `VOLKIT_TASK_BOARD_URL` | unset |
| Cases | cases | `VOLKIT_CASES_URL` | unset |
| Onboarding guide | guide | the guide's own URL, in `dashboard/onboarding.json` | never |
| Team chat | chat | `VOLKIT_TEAM_CHAT_URL` | unset |
| the person to ask | person | `VOLKIT_HELP_NAME`, at the team chat's address | unset |

The kind says what the place is, so a place is named for what it is and not for what it
happens to be called. The note says how much of the place is waiting, or who to ask: the
open tasks that are the person's, the cases needing attention, the team's channel. The
counts are the board's and the cases app's own, read from the same places the cards read
them, so nothing is counted twice and no copy is kept. A place with nothing waiting says
nothing, and a board that cannot be read gives no number at all rather than a wrong one.

The bar carries the places a volunteer goes to and nothing else. A place an admin has
written down for one of them is a link to it, and a place the settings do not name is
not a place in the bar: the footer's own list holds it, and the footer's own list is
where an admin's places live.

Two places that are not the same place keep their own rows even when a deployment points
them at one address: the guide and the team chat are two places, and one of them
silently vanishing would be worse than one address being a link twice.

## Footer

Under every page: what the workspace is, and the places it goes to. Its note says what is
brought together here (published cases, tasks and updates) and that private case records stay
in the cases app.

Its links are the nav places, the rows the nav bar shows, so the two name the same tools.
`dashboard/footer.py` gives each one an address a browser follows: the shared post's page
is read from other hosts, so a path on this app becomes an address on this app's own host.
A place with no address is left out.

Under the note are the site's own pages. They are not in the nav bar.

For a signed-in person the same group also holds "Your data" (`/me/data/`), always: it needs no setting. It opens in the same tab.

| Setting | What |
|---|---|
| `VOLKIT_ABOUT_URL` | The "About & contact" link. Unset, or not https: no link |
| `VOLKIT_PRIVACY_URL` | The "Privacy" link. Unset, or not https: no link. Set it once the page is published |
| `VOLKIT_FEEDBACK_URL` | The "Had a problem? Tell us" link, for signed-in people: a chat channel or a form. Unset, or not https: no link |

## Dashboards

A dashboard is a file, `dashboards/<name>.json`, its cards in default order. The order in the
file is the order a person reads them.

```json
{
  "title": "Home",
  "cards": [
    {"id": "index", "sidebar": true, "title": "Getting started",
     "tag": "volkit-getting-started", "script": "embed/volkit.js"},
    {"id": "people", "w": 8, "title": "People", "app": "crm", "tag": "crm-people"},
    {"id": "mine", "w": 4, "title": "Mine", "tag": "volkit-mine", "script": "embed/volkit.js"},
    {"id": "cases", "w": 8, "band": "cases", "band_title": "Cases that need a voice",
     "band_sub": "from the cases database", "title": "Cases that need a voice",
     "section": "dashboard/cases.html", "requires": "VOLKIT_CASES_URL"},
    {"id": "claims", "w": 4, "title": "Claims", "tag": "lt-claims",
     "script": "https://demos.linkedtrust.us/baobab/components/lt-claims.js",
     "attrs": {"data-up": "https://live.linkedtrust.us", "data-query": "our-group"}}
  ]
}
```

A card is one of:

- `template`: a template in this app.
- `section`: a template in this app that brings the whole card, heading and body, when the
  card's shape is not the usual one.
- `tag` + `app`: an app's web component, from its web components file. It gets `data-up` =
  the app's API and `data-app` = the app's URL.
- `tag` + `script`: this app's own web component, from its static files (start from
  `static/embed/kit.js`), with `data-up` = this app.
- `tag` + `script` as a full URL: a component from a library. Its origin must be an app's
  (add the library under Apps), because a script on the page runs as the viewer.

`attrs` adds `data-*` attributes to the element, on top of the `data-up` and `data-app` it
gets from the card's kind. `requires`: shown only while that setting is set. `w`: width out
of 12. The grid packs the cards left to right in the file's order, twelve columns a row,
so a card of width 12 is a band under the columns and reads after them. `sidebar`:
the card goes in the page's own column beside the grid, where it stays in view while the
page scrolls. `in_section`: the card sits inside a section, where the section's own heading
is — it is not a card of the grid, it has no place on it, and the section renders it.
`title_level`: `eyebrow` for a card whose title is a small
label; it is a heading all the same. A card that cannot be shown keeps its place and says it is not set up, and the reason is logged.
Each person's arrangement is theirs.

`band` groups cards under one name. The name of a band is said once, on the rail down
the left of the content column, and the cards of the band sit to the right of it. The
first card of a band carries the band's own name (`band_title`) and the line under it
(`band_sub`); that card's own heading is left out, so the name is not said twice. The
band is a card of the grid too — one that spans the whole width — so the grid packs it
as a row of its own and the cards of the band come under it. On a narrow screen the
band is a stack: its name comes first, then the cards under it.

The page has three areas: the sidebar on the left, the rail down the middle, and the
narrow column on the right. The sidebar is the page's own column, not the grid's: a card
there is not arranged, and it does not move. On a narrow screen the grid is one column,
and the cards come in the order of the columns: the middle column from the top, then the
narrow column beside it.

Above them the page's name and the grid's own controls (All cards, One at a time, Reset layout)
share one row: the name on the left, the controls on the right. On a narrow screen the
controls wrap to a row of their own, still at the right. The page marks the place for
them with `data-grid-tools`, and the grid puts its row of controls there.

Getting started folds away on a narrow screen. There the card stands above everything
else, and an open list pushes the rest of the page down, so the card's heading carries a
"Show" button that opens it. On a wide screen the list is beside the other cards, stays
open, and the button is not there. Once every step is done the list is folded at every
width, with the button at every width.

`sidebar`: the card sits in the page's own column, beside the grid, and stays in view while
the page scrolls. It has no `w`: the page gives it its width. A card of the grid cannot do
this: the grid holds a card in a cell, and a card cannot travel out of its cell.

An app (its URL, API and web components file) is a row under Apps in the admin. Each app's
backend decides what the viewer may see; this app holds no permissions.

## Links

The certificate rows gained keys for levels (`level`, `level_label`, `next_level`, `history`, on a
certificate that has levels only), and `CertificateRequest` gained `level`. Fields were added;
none was removed or renamed, and no address changed. `/api/me/certificates/<slug>/request/` takes an optional body `{"level"}`, and a levelled row adds `levels`; a request with no body is as it was.

`/`, `/robots.txt`, `/d/<dashboard>/`, `/onboarding/`, `/amplify/<id>/`, `/tasks/<id>/`,
`/certificates/requests/`, `/me/data/`, `/me/data/download/`, `/people/deletions/`, `/api/me/certificates/`, `/api/me/certificates/<slug>/request/`,
`/api/certificates/requests/<id>/issue/`, `/static/certificate_requests.js`, `/static/certificates.js`,
`/api/articles/team/`, `/api/articles/mine/`, `/api/amplify/`,
`/api/amplify/<id>/`, `/api/me/tour/`, `/api/me/notifications/`, `/api/me/notifications/seen/`, `/api/amplify/<id>/share/`, `/api/amplify/ghost:<id>/share/`, `/api/events/`, `/api/events/<id>/`, `/api/events/<id>/steps/`, `/api/cases/`, `/api/asks/`,
`/api/asks/<id>/`, `/api/asks/<id>/draft/`, `/api/activity/mine/`, `/api/news/`,
`/static/embed/volkit.js`, `/static/embed/volkit.css`, `/static/embed/grid.js`,
`/static/amplify.js`, `/static/amplify/schema.mjs`, `/static/events.js`, `/static/events/schema.mjs`, `/static/cases.js`,
`/static/activity.js`, `/static/asks.js`, `/static/ask/schema.mjs`,
`/static/task.js`.
Added: `/me/data/`, `/me/data/download/`, `/people/deletions/` and, on `/api/nav/`, `me.data_url`; no key was removed or renamed. Added earlier: `/api/board-claims/`, `/api/board-claims/<id>/done/`, `/api/board-claims/<id>/`. Board rows in
`/api/tasks/` gained `claim` and `points`, and `/api/activity/mine/` gained entries of kind
`board-done` ("Finished a board task"); no key was removed or renamed. No new setting: the claims
use `VOLKIT_TASK_BOARD_URL` and `VOLKIT_TASK_BOARD_PROJECT`, and are off when those are unset.
Published link shapes never change (CONTRACT.md section 4). `/api/articles/mine/` keeps its path; its rows gained `label` and, on a published post, `url`.
