# VolKit — working rules

Read [AGENTS.md](AGENTS.md) first: this app's rules, and
[baobab's AGENTS.md](https://github.com/Cooperation-org/baobab/blob/main/AGENTS.md), its checks
on a diff. This file adds the engineering workflow and the quality standards below.

## What this is

VolKit is the Raise the Voices volunteer dashboard: one page, what is next for me. A dashboard
app: sign-in, a nav bar, and dashboards of web components from other apps, each person
arranging their own. It holds no permissions and no list of members: each app's backend
decides what the viewer sees. It grows by cards, not by pages, and copies no data: a record
another system owns is shown there and linked to by URL.

## Where things are

| Path | What |
|---|---|
| `config/settings.py`, `config/settings_test.py` | Every value from the environment (django-environ); `.env` is read at startup, except under tests, where the values are fixed: SQLite in memory unless `DATABASE_URL` is set (CI also runs the suite on Postgres) |
| `dashboard/models.py` | The only tables: `Identity`, `App`, `NavPlace`, `DashLayout`, `OnboardingState`, `Certificate`, `Task`, `TaskClaim`, `BoardClaim`, `PointsRule`, `ClaimRule`, `CertificateRequest`, `Event`, `ShareablePost`, `PostShare`, `CompanyAsk`, `CompanyAskDraft`, `CompanyAskShare` |
| `dashboard/cards.py` | The rules for a card: what a dashboard file says, what shows, what is left out |
| `dashboard/views.py`, `dashboard/templatetags/` | The pages: `/`, `/d/<dashboard>/` and `/amplify/<id>/`; `element_card` renders a custom element with its `data-*` attributes |
| `dashboard/layouts.py`, `dashboard/nav.py`, `dashboard/onboarding.py`, `dashboard/tasks.py`, `dashboard/amplify.py` | The endpoints: `/api/me/layouts/<dashboard>/`, `/api/nav/`, `/api/logout/`, `/api/me/onboarding/`, `/api/tasks/`, `/api/tasks/<id>/`, `/api/tasks/<id>/claim/`, `/api/me/certificates/`, `/api/me/certificates/<slug>/request/`, `/api/certificates/requests/<id>/issue/`, `/api/amplify/`, `/api/amplify/<id>/`, `/api/amplify/<id>/share/` |
| `dashboard/events.py`, `dashboard/event_steps.py` | `/api/events/` and the five task steps of an event. An event with a step someone took is never deleted: `DELETE` switches it off (`200 {"archived": true}`), so its steps stay outside the claim limit. Changing an event never brings back a step an editor archived |
| `dashboard/cases.py`, `dashboard/team.py`, `dashboard/members.py`, `dashboard/certificates.py` | `/api/cases/`, the team card's read and write, and the certificates' endpoints |
| `dashboard/views.py` (more pages) | `/onboarding/`, `/tasks/<id>/`, `/tasks/completions/`, `/certificates/requests/`, `/people/` |
| `dashboard/asks.py` | The "Ask a company to help" endpoints: `/api/asks/`, `/api/asks/<id>/`, `/api/asks/<id>/draft/`, `/api/asks/<id>/share/` |
| `dashboard/activity.py`, `dashboard/news.py` | The "What happened" endpoints: `/api/activity/mine/` (this app's own record of the person's doings) and `/api/news/` (this app's own site posts, from Ghost) |
| `dashboard/linkedtrust.py` | Publishing one public claim on LinkedTrust when staff issue a certificate; off unless `VOLKIT_LINKEDTRUST_*` are set. The only place that writes to LinkedTrust |
| `dashboard/people.py`, `/people/`, `manage.py add_people` | Adding people: one email makes an account here (`ensure_account`), an internal user in the CRM Elm reads (Odoo JSON-RPC) and a member of the one task board project (Taiga) named by `VOLKIT_TASK_BOARD_MEMBERS_PROJECT`, or the only project in `VOLKIT_TASK_BOARD_PROJECT` (with several and none named, not added to the board). Admins (`is_staff`) only; each place off when its settings are unset. The account is made here for the team card too (`dashboard/members.py`) |
| `dashboard/board.py` | The task board's work, read from Taiga: the listed projects, tasks and user stories, the strict projection, the time budget and the cache, and `board_item()`, one fresh read of one item. The only place that talks to the board |
| `dashboard/expiry.py` | How long an unfinished claim is held, and letting go of those that ran out |
| `dashboard/boardclaims.py` | A volunteer's claim on a board item: `POST /api/board-claims/`, `POST /api/board-claims/<id>/done/`, `DELETE /api/board-claims/<id>/` |
| `dashboard/navtools.py` | The places in the nav bar: the tools, each from a setting or from the onboarding guide's own URL |
| `dashboard/footer.py` | The places in the page's footer: the nav places, each with an address a browser follows |
| `dashboard/auth.py`, `dashboard/session.py`, `dashboard/security.py` | LinkedTrust sign-in, linking an account only by a verified, unique email (an unverified one is never stored; a verified one changed at LinkedTrust replaces the old at the next sign-in, unless another account has it); what the sign-in leaves in the session; `EmbedSessionAuthentication` (X-Embed, Origin), `ScriptPolicyMiddleware` (CSP) |
| `dashboard/admin.py`, `dashboard/adminsite.py` | The Django admin: each table's page, and the headings its home puts them under |
| `dashboard/context.py`, `dashboard/net.py` | The page's own facts (its name, its own origin, the cases URL); the origins, written once; `open_secret`, how a request with a secret is sent: it follows no redirect to another host |
| `dashboard/static/fonts.css`, `dashboard/static/fonts/` | The two typefaces, Inter and Newsreader (variable woff2, latin and latin-ext), served from this app. `base.html` preloads the two latin files and links `fonts.css` before `theme.css`; no request leaves the page for a font |
| `dashboard/static/embed/` | `kit.js` (the shared kit), `nav.js` (`<site-nav>`), `grid.js` (the `<dashboard-grid>` door), `volkit.js` and `volkit.css` (the cards, and their own styles), `theme.css` (`--theme-*`); `grid/` (the grid's parts, ES modules, and `grid.css` beside them, see The grid); `vendor/` (GridStack, third party. Do not edit) |
| `dashboard/static/next.js`, `dashboard/static/next/schema.mjs` | The "Do this next" element, and the rules of its form (Zod); `dashboard/static/vendor/zod.mjs` (third party. Do not edit) |
| `dashboard/static/amplify.js`, `dashboard/static/amplify/schema.mjs` | The Amplify element (`<volkit-amplify>`, `<volkit-share>`), and the rules of its form (Zod) |
| `dashboard/static/cases.js` | The "Cases that need a voice" element (`<volkit-cases>`) |
| `dashboard/static/asks.js`, `dashboard/static/ask/schema.mjs` | The "Ask a company to help" element (`<volkit-company-ask>`), and the rules of its form (Zod) |
| `dashboard/static/activity.js` | The "What happened" elements (`<volkit-news>`, `<volkit-my-activity>`): the groups, the times, and the merge with the other apps' components |
| `dashboard/templates/dashboard/` | `base.html`, `landing.html`, `login.html`, `dashboard.html`, `next.html`, `cases.html`, `amplify.html`, `amplify_post.html`, `activity.html`, `activity_all.html`, `cards/` |
| `dashboard/templates/dashboard/_footer.html` | The page's footer: what the page is, and the places it goes to |
| `dashboard/templates/403.html` | The page a refused person gets (`PermissionDenied`): the nav, the footer, one sentence that the page is for the team's editors, and "Back to the dashboard". Nothing of what the page holds. A staff page refuses by raising `PermissionDenied`; an `/api/` endpoint keeps its JSON |
| `dashboards/home.json` | The cards of the home dashboard, in default order |
| `dashboards/activity.json` | The cards of the "What happened" page (`/d/activity/`) |
| `ghost/` | Ghost Content API (team posts) and Admin API (the person's own drafts); `/api/articles/team/`, `/api/articles/mine/` |
| `deploy/` | The ansible deploy, run on the server itself (`example-vars.yml` is the template for `vars.yml`, never committed); `seed.json` holds the apps and nav places a fresh deploy gets. Rows that exist are never changed |

## Run it

```
uv venv && uv pip install -r requirements.txt
cp .env.example .env          # fill in DATABASE_URL and the OIDC client
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py runserver 8000
.venv/bin/pytest
```

Production: `gunicorn config.wsgi:application`, after `manage.py collectstatic`. Locally
without an OIDC client: sign in at `/admin/` as the superuser, then open `/`. The Ghost keys
and the cases URL are optional: unset means that card is off, not an error.

## Product rules that hold here

From baobab, as checks on a diff:

- **One home per fact.** Name the system that owns the fact (contacts: the CRM; tasks: Taiga).
  If it is another system, link to it by URL; do not copy it here. The task board's tasks are
  read, not copied: the row says what the board says, and the board's own address is on
  the row, so the work is done where the task lives. The one exception, the owner's call: a
  `BoardClaim` row keeps who took an item, its id, its title when it was taken, and when it was
  finished and for how many points. A claim is a fact of this app (who earned what), and the
  title is kept so the person's history reads after the board changes. Nothing else of the
  board's work (no description, status, tags or assignee) is stored.
- **Backends do not call each other.** No client for another backend in a backend. One
  exception, the project owner's call: adding people (`dashboard/people.py`) makes the person
  a user in the CRM and a member on the task board, so one email lets them start everywhere. A second exception, also the owner's call:
  issuing a certificate publishes one claim on LinkedTrust (`dashboard/linkedtrust.py`, the only
  place that writes there). Claims are public, so nothing about a person goes in one but their
  LinkedTrust ID: no name, no email, nothing from their profile. VolKit reads
  Ghost and Taiga, both outside the dashboard family, and copies nothing: a title, a link, a
  status, a project's name.
- **Access comes from the sign-in**, checked by this backend on its own data, every request.
  Never grant access from a mapping of accounts between systems. `data-*` attributes are
  never a permission.
- **A web component talks only to its own backend**, given as `data-up`. No hostname in the
  file.
- **No shared code between pieces.** `embed/kit.js` is copied, not imported.
- **Unset setting means off**, never an error: the card stays and says it is not set up.
- **Say which.** A card on an outside source tells apart nothing to show, not set up and
  cannot be reached. A failed read is never drawn as an empty list. Anything that is left off
  says why (an unverified email, a write that is not set up), so nobody is lost or misled.
- **Sign-in** with `django-linkedtrust-auth`. No password path, no token where page JavaScript
  can read it. Link to an existing account by email only when verified and unique.
- **No section leaves the page.** A card with nothing to show, or whose source is down,
  stays. It says so in one quiet line (`kit.empty`), and its
  heading stays. No "Loading…", no "Sign in to see this", no sample
  data. No sensitive record in a component: the cases app keeps the records, VolKit shows
  counts.
- **A person's layout is theirs.** Code never rewrites it.
- **Published links never change.** The URL shapes are listed in docs/reference.md under "Links".

## Django and DRF

- Run things through the project virtualenv: `.venv/bin/python`, `.venv/bin/pytest`.
- PEP 8: four spaces, `snake_case` for functions and variables, `PascalCase` for classes. Type
  hints on new functions where they help.
- Validate everything that comes in: DRF serializers, or explicit checks where there is no
  serializer. Watch for N+1 queries: `select_related`, `prefetch_related`.
- A model change ships with a migration and a test. A view module ends with its own `urls`
  list; `config/urls.py` includes it, so an app's API surface stays inside the app.
  `dashboard/models.py` is the only file with tables.
- Pages are Django templates; there is no build step for CSS or JS: `dashboard.css` and
  `embed/theme.css` are served as they are.

## The external systems

Ghost holds the articles; VolKit reads them and copies nothing.

- `ghost/client.py` is the only place that talks to Ghost. It stays out of the views.
- Team posts: the Content API, the newest four, cached five minutes. Own posts: the Admin API,
  matched by email, never cached, and only when the sign-in said the email is verified.
- Ghost unset: `/api/articles/...` answers `404`. Ghost down: `503`, and the card says it cannot be loaded. A request
  to Ghost times out after five seconds, and a failed read of the Content API is kept for
  30 seconds (both reads share it), so a dead Ghost costs one wait, not one per page; the Admin key is `id:secret`, its token HS256, five
  minutes. The cases app has its own sign-in; its card is a link until VolKit knows its URL.

The task board (Taiga) is reached in two ways, and each has its own secret. They are
different things, both are wanted, and unsetting one does not unset the other.

- `VOLKIT_TASK_BOARD_AUTH` is an `Authorization` header for a project admin on the board's
  own API. It writes a membership straight to Taiga (`POST /api/v1/memberships`).
  `dashboard/people.py` uses it.
- `VOLKIT_TASK_BOARD_TOKEN` is a shared secret sent as `X-Volkit-Token`, and the board does
  the writing (`POST /api/v1/team/members`). `dashboard/members.py` uses it.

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
email is verified. A write lets the roster this app holds go, so the card never shows a
list that has gone stale — and so does a write from the **Add people** page.

The **Add a member** button is the control the person presses, and the page changes under
their finger when they do. Two rules keep that press from being missed: the button is made
once and kept, and stays on the page while the form is open (out of the way, but whole),
because a browser that sees the pressed control leave the page mid-press can drop the tap;
and the form is brought into view and given the keyboard after the press is finished, not
during it.

## The frontend components

- `dashboard/static/embed/*.js` is vanilla JavaScript: no framework, no build step, no shadow
  DOM. A component takes its styling from the page, by tag name, and a published one brings its
  own stylesheet with it: `volkit.js` loads `volkit.css`, so a card looks the same anywhere.
- A component is a custom element. It gets `data-up` (its backend), `data-app` (the app's
  page), and whatever `attrs` the dashboard file adds. The grid is the one with parts, in
  `dashboard/static/embed/grid/` (see The grid).
- Build the DOM with `textContent` and `document.createElement`, never `innerHTML`.
- `kit.js` holds the shared kit: `getJSON`, `post`, `request`, `empty`, `changed`; `kit.empty(host, message)` draws the card's one quiet line.
- Look and feel lives in `theme.css` as `--theme-*` variables, the one place the values are
  written: a warm light page with white cards, dark brown ink and a purple accent.
  Newsreader for the headings, Inter for the text, hairlines, a soft shadow under a card.
  The page is light by default and goes dark only when the person chooses it with the toggle
  in the nav bar; `theme.js` keeps the choice in `localStorage` (key `volkit-theme`). Only a
  page that loads no `theme.js` follows the reader's system.
- **Colours and type come from `theme.css`.** Every colour, surface, border, text, state and
  accent is a `--theme-*` variable there, and so is every size, weight, tracking and leading:
  the scale is the theme's. `dashboard.css` and a component's styles name the variable,
  never a hex, an rgba or a size.
  The type scale is `--theme-size-*`, one step per job, and it is a ladder: the steps go
  down. The spacing scale is `--theme-space-*`; the widths, the hairlines, the focus ring
  and the durations have their own names. A test holds `dashboard.css` to that: it writes
  no size of its own (a media or a container query takes no `var()`, so those are the exceptions).
- **One rule, one place.** A value two files need is written once and read from there; a file
  does one thing. Nothing is copied to keep a file self-contained, except a published
  component's fallbacks: `nav.js`, `grid.css` and `volkit.css` carry the theme's values for a
  page that loads no `theme.css`, and a test holds those fallbacks to it.
- `dashboards/home.json` is the card list: `template`, `section`, or `tag` with `app` or
  `script`; `app` may add a relative `script` path for a second file of that app. A `section` is a card that brings its own heading and body. `w` is
  the width out of 12. The grid packs the cards left to right in the file's order, twelve
  columns a row, so a card of width 12 is a band under the columns and reads after them.
  `sidebar` puts the card in the page's own column beside the grid, where it
  stays in view while the page scrolls. `in_section` puts the card inside a section, where
  the section's own heading is: it is not a card of the grid, it has no place on it, and
  the section renders it. `requires` names a setting; the card shows only
  while it is set. `title_level` is the level of the card's title: a heading, or `eyebrow`.
  `band_title_in_card` says the card that heads a band carries the band's name in its own
  heading row, so the band leaves the name out of its own row.
- One slot per topic, one implementation per slot: a link now, an app's component later. The
  change is that card's `template` becoming `app` and `tag`. Slots sit in the order a person
  reads them, and that order is a coordinator's call.
- The link a card points at is the one the system that owns the record uses. Keep its shape.
- A card's link to another site opens in a tab of its own (`target="_blank"`, `rel="noopener noreferrer"`),
  so the dashboard stays where the person left it; a link to a page of this app stays in the tab. The nav
  bar and the footer are the way between the apps and stay in the tab. Another app's component keeps its own
  links. Where an address may be either, the file's `away()` decides by the origin.
- A card that cannot be shown keeps its place and says it is not set up, and the reason is
  logged; only a nameless entry or a part inside a section is left out. Never show it broken.
  Another app's card carries a line that shows if the component hides itself or never loads.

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
  one is known, the row's button in `next.js` goes to the board's front page (`board_url`).
  The settings: `VOLKIT_TASK_BOARD_URL`, `VOLKIT_TASK_BOARD_PROJECT`, `VOLKIT_TASK_BOARD_TAG`,
  `VOLKIT_TASK_BOARD_MEMBERS_PROJECT`, and `VOLKIT_TASK_BOARD_WEB_URL` for an item's page when
  there is one.

**Board claims** (`dashboard/boardclaims.py`, table `BoardClaim`, singleton `PointsRule`):
- A claim is `(user, item, title, claimed_at, done_at, points)`. `item` is the row's id,
  `board:<slug>:<kind>:<ref>`, checked by a strict pattern; only projects in
  `VOLKIT_TASK_BOARD_PROJECT` can be claimed. One holder per item (`UNIQUE(item)`): another
  person gets 409 with the holder's name; the same person again is the same claim.
- A claim is made only on an item the current `board_tasks()` read shows open. The board is never
  written to.
- An item the board assigns to somebody else cannot be claimed (409, and the row carries
  `assigned_elsewhere`, so it has no button). The board tells a name only, so it is compared
  with the person's name, as the nav's "open for you" count is.
- "I finished it": one fresh read of that item (`board_item()`: not cached, 5 s in all, no
  credentials, description never read or logged). Closed (`is_closed` true, or the status's
  `is_closed` true) sets `done_at` and `points` in one transaction. Still open: 409. Unreadable,
  404, timeout, another item's answer: 503, nothing awarded. Who closed it on the board does not
  matter.
- No undo. The holder may let go of an unfinished claim (the row is deleted); a finished claim is
  deleted by nobody, only by the account's deletion (the admin refuses too).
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
  "I finished it" checks the board; "Let it go" removes the row.
- Board settings unset: the endpoints answer 404 and no row has a claim control.
- The closed shape of a board item has not been seen on the real board; the code accepts both
  `is_closed` and `status_extra_info.is_closed`, and nothing else counts as closed.

**Claim limits** (`dashboard/claimlimits.py`, singleton `ClaimRule`, set in the admin): one person takes
`per_day` tasks in a day (default 1) and `per_week` in 7 days, today included (default 3), by the server's
date; 0 is no limit. Local and board claims are counted together; an event's steps are not. A claim let go
no longer counts. A refusal is 429 with the reason. The row that was pressed says it, under its button, and so does the
card's status line; a claim that fails for any other reason is said in the row too.

The limit is said before it is met. `GET /api/tasks/` carries `claim_limit`: `per_day` (0: none),
`can_claim` (whether another ordinary task can be taken now) and `reason`, the refusal's own
sentence when it cannot, empty otherwise. `claimlimits.refusal()` is the one place that counts and
the one place the words are; the 429 and the list both read it, and the list's read locks and
writes nothing. A task row carries `claim_limited`: false for an event's step, which the limit
does not count. The card says "You can take 1 task a day." in one quiet line above the lists
while `per_day` is not 0, and at the limit every "Claim this task" the limit holds back, the
board's and this app's own, is disabled with the reason under it; an event's step stays open.
The card works nothing out: after a claim or a letting go it asks the list again and takes only
`claim_limit` from it. Editors are held to the limit like anyone.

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
person who holds nothing gets the order unchanged. In `next.js` (`split`) every row the reader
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

**A claim runs out.** A claim that is not finished is held for `PointsRule.claim_days` (1..365,
default 5, the admin's), or for the task's own `Task.claim_days` (admin only) when it has one.
Past that it is let go when the work is next listed or taken (`dashboard/expiry.py`), and the holder
is told the day ("Yours until …"). A board claim is let go only while the board still lists its item
as open: one that left the list may be closed, and its holder still has "I finished it". A finished
claim is never let go.

**Points.** `Task.points` (`POINTS_MIN`..`POINTS_MAX`, 1..100, default 1) is set by the editor where the
capacity is set: the form, the API, the admin. Marking a task done writes `TaskClaim.points = task.points`
in the same transaction as `completed_at`; undo clears both; a database check (`claim_points_iff_done`)
holds the two together. A later edit of the task's points does not touch a finished claim. A person's total
is `points.total(user)`, the sum of their finished claims, worked out on read and never stored; archived
tasks count, onboarding gives none. `/api/nav/` adds `me.points` (an integer) and `nav.js` shows it beside
the name, hidden at 0. After a finish or an undo on the page (`next.js`, `task.js`, `events.js`) the card says
`kit.changed('points', id)`, and the bar reads `/api/nav/` again and repaints the chip only; where no card
says it, the bar is as it was. Levels and certificates do not read it.

## A task's own page

`/tasks/<id>/`: what a volunteer is to do, and what they can do with it. It is not a public
page like a post's: it says who holds the task and whether it is done, so it needs a sign-in.
The facts are the server's — the full description, the team, the tags, how long it takes, what
it earns — and the actions are the volunteer's own: claim it, let it go, or mark it done. A task of several places shows counts, no names, and
"Full" when no place is left. With a deadline it says "Due 14 Jan 2027" and, beside it, "Overdue"
when the server says the task is past its day and the reader has not finished it. A task with
no date says nothing of one.
A task that is an event's step gives the step's link (`tasks.step_link`: `url`, `label`), read from the
event each time and never stored, under the words the events card uses, in a new tab: on the page under
the description, and on its row in "Do this next" (`step_link` on `/api/tasks/` rows, `null` for any other
task). A test holds the words to `events.js`.
A task's own link (`Task.url`) is shown at the foot of the page as "Link" with its host: it is whatever
the editor gave, not always the task board.
`dashboard/static/task.js` is the row of buttons under them. An act has one name: the buttons are
"Claim this task", "I finished it", "Let it go" and "undo done", words the list in "Do this next"
writes too, and a test holds the page's words to `next.js`.

The description keeps its lines, as it does in the list (one rule in `dashboard.css` for both):
a line break and a blank line are shown as written. It is text and stays text: no markup is
made of it. The one thing made of it is a link out of an `http` or `https` address written in
it (the owner's call), in a tab of its own, with the address as its words: the `linked` filter
on the page and `linked()` in `next.js`, the same two rules. Every other word is escaped or set
as text, so a tag in a description is shown, never run.

The page has a "Back to the dashboard" link at the top, the same link as the **Add people**
page's (`.people-back`), on every state of the task: taken, done, archived, over.

The page stays true after a press. Every sentence is the template's, written once: the parts a
press changes (the status line, "Yours until …", when the reader took and finished it, what it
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
is reached. The staff see what has been done on `/tasks/completions/`, and can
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
`/certificates/requests/`: who asked, when, and the names of the tasks they finished. They
paste a link to the certificate wherever it lives (http or https, at most `CERT_LINK_MAX`) and
press Issue (the page asks first; `POST /api/certificates/requests/<id>/issue/`). Only the link, `issued_at` and
`issued_by` are kept; staff may instead press Reject (`POST /api/certificates/requests/<id>/reject/`, a
required reason the person reads): the row is kept with `rejected_at`, `rejected_by`, `reject_reason`, the
card says "Not approved" beside the request button, nothing earned is taken away, and asking again opens the
same row. Nothing is uploaded and nobody is emailed. The row then reads `issued`
with the link. Issued is read from the request row, never worked out again, so a task that is
archived or taken back later does not take it away. The row's states are `in_progress`,
`ready`, `requested`, `issued`; the card says so when nothing is started and nothing is asked.

**Publishing on LinkedTrust.** With `VOLKIT_LINKEDTRUST_CLIENT_ID`, `_CLIENT_SECRET` and `_URL` all set
(`linkedtrust.on()`; the address falls back to `OIDC_ISSUER`), the link is optional on issue. A given
link is the manual path and publishes nothing. An empty link publishes one claim (`POST {base}/api/claims`,
client id and secret in headers, subject `{base}/user/<Identity.sub>` for the current issuer, a number only;
a person with no such identity is refused and the link is pasted), then the claim is read back (`GET`, no
credentials) and must carry a `proof`: LinkedTrust saves an unsigned claim without saying so, so one without is
deleted and nothing is issued (fail closed; so is an answer with no claim id). A duplicate answer
(409 `DUPLICATE_CLAIM`) is the same claim, so a second press is safe. The call is made before, and outside, the
single `UPDATE` that issues; that one writes `issued_at`, `issued_by`, `link` (the claim's public page,
`{base}/api/share/<id>`) and `linkedtrust_claim_id` together, and a lost race answers 409 and leaves the claim.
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
line too, "Asked for. It needs N points again before the team can issue it.", so an ask never vanishes unsaid; it writes the level's name as text; its
colours are `--theme-level-*`. There is one certificate, Case Advocate, and it has the levels: migration 0030 starts its row at Silver 2, Gold 3, Platinum 5, only when the row has no levels, and the admin changes the three numbers whenever they like. The badge beside the name is the highest level the team has *issued*, and nothing before.

Staff also get a card in the sidebar under Getting started: "N certificate requests waiting"
and a "Review requests" link to `/certificates/requests/`
(`dashboard/templates/dashboard/cert_requests_waiting.html`). The server reads the count with
`certificates.open_requests()` for `is_staff` only, so a volunteer's page makes no query for it
and has no markup for it; at zero the card stays and says none are waiting. The nav's account menu reads the
same function.

## The way into the control dashboard

A superuser gets a strip at the top of the home page, above the heading row
(`dashboard/templates/dashboard/_admin_strip.html`): "You help run this site", a line on what
the control dashboard (the Django admin) is for, and the button "Open the control dashboard" to
`/admin/`. It is there so the people who run the site need no address. The server decides who
sees it: `is_superuser` only, so an editor and a volunteer get no markup for it, and it is on
the home dashboard only. It carries no permission; the admin checks the person itself.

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

Every post has a page of its own, `/amplify/<id>/`, and that is the link the share buttons
(Share…, Bluesky, X, LinkedIn, WhatsApp, Copy link) carry: a real page, with the facts on it and
where the post points, and the Open Graph tags a link preview needs. The page is public,
because a post is made to be shared; the address is built from the request, so it is right
on whatever host this app is answered on. Delete in the page only takes a post off the board; its link then says it is no longer
offered (`amplify_gone.html`). A share is written down per person (`PostShare`),
and the card says "Shared" beside a post this person has shared; nobody else sees it. A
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
on (user, ask), the same shape as `TaskClaim` and `PostShare`. Nobody else sees them, and
nothing the volunteer writes ever changes the shared ask. The two share buttons carry the
volunteer's own words once they have written some, and the editor's quote otherwise.

"Edit the draft" opens the editor in the place of the quote, in the card: a box to write
in, with Save and Cancel under it. No modal, no jump. `dashboard/static/ask/schema.mjs`
holds the rules of the form and exports `LIMITS`, which a test holds to the model's own
limits.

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
cases app, and its styles live in `dashboard.css`, not `volkit.css`.

The staleness steps (a case that has gone 30 days without a report is stale, 90 is
urgent) are the cases app's own, so the card and the app that holds the case say
the same thing about it.

## The "What happened" section

Two cards of the grid on one band, "What happened": **News** and **Your activity**, what is
new and what the signed-in person has done. Each brings its own section and stays when it
has nothing to show, with its heading and one quiet line.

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

## The nav bar

`dashboard/static/embed/nav.js` is `<site-nav>`, mounted on this app's pages and on any
other app that loads the file, so every place looks like one. The bar is one row: the
site's name on the left, the places a volunteer goes to in the middle, and the person who
is signed in on the right. The name opens a menu with what is known of them and Sign out.
Below 1100px the places would not fit in that row, so they go behind a "Menu" button and
open under the bar.
A place is words on the bar's own ground: its name, and no box, no fill, no icon, no mark
of what it is and no arrow. Beside the name is the place's note, on the same line: how many
of the board's items (an open task, or a story with no task to do) are this person's, how many cases need attention, the
channel the team talks in, the name of the person to ask. The page you are on has a ground
of its own.
Its facts come from `GET /api/nav/`: `site`, `places`, `me`, `login_url`, `tools`.
`me.links` is the server's list of staff pages for the account menu, under the name and above Sign out, headed "For editors": empty for a volunteer, so the menu is as it was; for `is_staff` the certificate requests (with the number still open) and the finished tasks; the Django admin only for a superuser or someone with a `dashboard` permission. "Add people" stays a place in the bar.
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
footer is the app's own chrome: what the page is, and the places it goes to. It says what
the workspace is composed from — published cases, tasks and updates — and that private case
details are never shown there.

Its links are the nav places, the rows the nav bar shows: `dashboard/footer.py` reads them
and gives each an address a browser follows, so a path on this app becomes an address on
this app's own host. The shared post's page is read from other hosts, so the links there
are absolute. A place with no address is left out: an unset place means off, never an error.

## The grid

`dashboard/static/embed/grid.js` stays one file and one plain script: another app mounts the
grid with one script tag, and that URL is a published shape. It loads the parts in `grid/`,
ES modules reached only through it; a part is not a published link.
One part, one job: the element (`element.js`), the arrangement (`state.js`), the server
(`api.js`), the controls (`toolbar.js`, `add-menu.js`, `tabs.js`), the card's heading
(`card.js`), the line that says a card was hidden (`notice.js`), the watching (`watchers.js`), the DOM (`dom.js`), the styles (`styles.js`).
A part that does two jobs is two parts. The door's comment lists them and is kept true.
`grid/grid.css` sits beside the parts; the page links it. `styles.js` keeps a copy of the
layout rules for a page that loads only the script; a test holds the copy to the stylesheet.
The grid reads a person's arrangement and saves what the person did. It never rewrites it.
Each card's heading also has a move button: its arrow keys move the card, saved the same way a drag is.
A band card with no heading of its own gives its name in `data-title`.
Hiding a card (×) is said: `notice.js` draws one quiet line at the foot of the window, a `role="status"`,
that names the card and offers **Undo**; the first one also says where hidden cards wait ("Add a card").
Undo puts the card back where it was and is saved as any change is. The line leaves by itself
(`NOTICE_MS`), not from under a pointer or the keyboard, and when the person changes something else.
**Reset** asks first (`window.confirm`, in `toolbar.js`), whatever the arrangement is: declined, nothing
changes and nothing is saved; accepted, it is the default again, with its own Undo in the row of controls.

## The page coming in

The dashboard page is held behind a placeholder until its cards have answered, then the cards come in
together. The grid element says `data-state="pending"` from the page's first byte (`dashboard.html`) and
`ready` when the cards come in (`grid/element.js`, `arrive()`, `unveil()`) or when the grid could not load.
`grid/settle.js` says when: three calm frames in a row (no `aria-busy`, no undefined element) and the
fonts ready, or `SETTLE_MAX` (3.5 s), whichever is first. `grid/entrance.js` then brings the cards in, top
to bottom and left to right, `--theme-stagger` apart; a card below the fold comes in when it is scrolled to.

The hold is CSS only (`dashboard.css`, "The page coming in"), and only for a page with scripting: the
sidebar, the grid, the tools, the tour button and the footer are `visibility: hidden` while the grid is
pending, and `.dash-boot` (two cards beside three, bars and no words, `aria-hidden`) stands over the
columns. Both let go by the clock after `--theme-boot-limit` (6 s), whatever the script does, so a card that
never answers does not hold the page. With less motion asked for, the cards still appear after the same
hold and only the rise is left out. The tokens are `--theme-duration-enter`, `--theme-stagger`,
`--theme-enter-distance`, `--theme-boot-limit` and `--theme-height-boot`.

## The page's columns

The dashboard page has two areas: the sidebar on the left, and the grid of cards beside
it. The sidebar is the page's own column (`dashboard.css`: `.dash-cols` and `.dash-side`),
not the grid's: a card the dashboard file marks `sidebar` goes there, it sticks to the top
of the column and stays in view while the page scrolls, and it is not a card of the grid —
the person cannot drag it about, and a card with nothing to show says so. Below the
width where the grid needs the whole page to hold its twelve columns, the sidebar sits
above the grid. The grid's own cards are placed by their width: the cards of the file are
packed left to right in the order they are written, twelve columns a row, and a person's
saved arrangement overrides that. A card may also say where it sits with `x` and `y`, and
then that is where it goes. On a narrow screen the grid is one column, and the cards come
in the order of the columns: the column on the left from the top, then the one beside it.

Above the two areas is the page's heading row (`dashboard.css`: `.dash-head`): the
dashboard's name on the left and the grid's own controls on the right, in one row, and on
a narrow screen the controls wrap to a row of their own, still at the right. The page
marks the place for them with `data-grid-tools`, and the grid puts its row of controls
there when it finds one; without a place they stay at the top of the grid.

Getting started folds away on a narrow screen (`volkit.js` and `volkit.css`: the
`gs-toggle` button and `gs-open`): there the card stands above everything else, and an
open list pushes the rest of the page down. On a wide screen the list stays open and the
button is not there.

## Security and data safety

- **Zero XSS.** Dynamic data reaches the page through `textContent` and
  `document.createElement`, never `innerHTML` or `insertAdjacentHTML`.
- **No secrets in the code.** API keys, hostnames and credentials come from the environment
  through `config/settings.py`; every new setting is added to `.env.example`.
- **Keep the checks between pieces.** CSRF protection; `credentials: 'include'` on cross-origin
  fetches; an explicit permission class on every `/api/` endpoint (`IsAuthenticated` unless the
  endpoint is public). A write from another origin needs `X-Embed: 1` and an `Origin` in
  `EMBED_ORIGINS`; refusals are logged.
- **The apps list is the trust boundary.** The CSP allows scripts from this app and from the
  apps' web components files only. A script on a dashboard runs as the viewer.

## Git and GitHub

- **Never commit to `main`.** Every task gets its own branch.
- **Start every branch from an up-to-date `main`, never from another feature branch.**
  `git fetch origin && git checkout -b feat/<task> origin/main`. A branch cut from an unmerged
  feature branch carries that branch's commits and files into your pull request, so the reviewer
  reads work this task never touched. If `main` moved while you worked, merge it in
  (`git merge origin/main`) before you open the pull request.
- **One task per branch, one pull request per branch.** The pull request holds this task's
  commits and files, and nothing else.
- **Split the work into one commit per change.** Every commit holds one feature, one component
  or one logical change, and nothing else. This holds for every task, small or large: a change
  that touches several features becomes several commits, and a change that touches one feature
  in several files stays one commit. Never bundle unrelated features, a large feature with its
  neighbours, or a whole redesign into one commit. A commit a reviewer cannot read on its own
  is too big: split it before it is committed.
- **Split before the pull request, not after.** When a branch holds work that spans several
  features, split it into focused commits before the pull request is opened or updated.
  Rewriting a published branch is done with `git push --force-with-lease`, so the pull request
  updates in place.
- **One commit per logical step**, atomic, Conventional Commits.
- **Authorship is the user's alone.** No `Co-Authored-By:` trailer, no AI attribution of any
  kind, in commit messages or PR descriptions.
- **One PR per finished feature**, opened when the whole feature works and is verified.
  Description: Summary, Changes, Testing. Never for half-finished work.
- **Merge with a merge commit** once the tests and the CI checks pass. Never squash, never
  rebase-merge.

Branch prefixes: `feat/` new behaviour for a person, `fix/` a bug, `refactor/` code changed,
behaviour not, `docs/` docs only, `chore/` tooling, dependencies, CI, deploy. The name is the
prefix, then the task in the imperative, lowercase, with dashes: `feat/ghost-admin-key`.
One task per branch.

Commit message: `<type>: <subject>`, imperative, under 72 characters. Types: `feat`, `fix`,
`refactor`, `test`, `docs`, `chore`, `build`, `ci`. The body says why, not what the diff says.

PR title: the same subject. PR body: Summary, Changes, Testing. Merge: a merge commit, so the
branch's commits stay readable: `git merge --no-ff <branch>` on `main`.

## Pushing from the user's machine

This session often cannot push: the container has no GitHub access, and a file written in
the container never reaches the user's machine. When the user says they will push from their
own machine (or gives this section's name), do the following once, without back and forth.

1. Do not run `git push`, do not ask for access, and do not offer a patch or bundle file:
   the user cannot download it. Everything they need is pasted in the reply, as text.
2. The commits to push are `git log origin/main..HEAD`. If new work was asked in the same
   message, do it first and commit it by the rules above (one commit per logical change,
   Conventional Commits, no AI attribution).
3. Name the branch by the rules above (prefix, then the task in the imperative, lowercase,
   dashes). One task per branch.
4. Give one shell script to paste in the repo root. It runs `git fetch origin && git checkout -b
   <branch> origin/main` (if the branch exists on their machine: `git checkout <branch> && git
   reset --hard origin/main`), then, for every commit, applies the real diff pasted in a quoted
   heredoc (`git apply <<'PATCH' ... PATCH`), runs `git add -A` and `git commit` with the full
   message (subject and body), then runs the checks of the Verification gate, and ends with
   `git push -u origin <branch>`. A plain push; `--force-with-lease` only when the branch
   already exists on the remote, and say why. Never redo the changes by hand with `sed` or
   a script: paste the diff, so what is applied is what was tested.
5. Test the script before giving it: clone into the scratchpad, check out the base commit, run
   the script without the push line, and `git diff` it against the real branch. The diff must be
   empty. If it is too large for one reply, split it into numbered scripts, each testable alone.
   Never shorten or summarise the diff, and never call a version tested if the pasted one is not
   the one that ran.
6. End in a few lines: what the script does, what to run after it, and what was not verified
   (for example, that the page was not opened in a browser). No apology, no question unless a
   decision is the user's.
7. If a pull request is wanted, give its title and body (Summary, Changes, Testing) as text.
   Do not create it.

## Verification gate

Before a task or a PR is called done:

1. `.venv/bin/pytest` — the whole suite, passing (`pytest.ini` names the settings).
2. The components parse. Every script under `dashboard/static/` that is not vendored:
   the plain ones with `node --check`, the ES modules (the grid's parts and the
   forms' schemas) with `node --check --input-type=module`. The CI workflow finds
   them with `find`, not with a list, so a new component is checked the day it lands.
3. `node --test tests/*.test.mjs` — the component tests pass.
   CI also runs the suite on Postgres (`DATABASE_URL=postgres://… pytest`, then `pytest -m concurrency`)
   and in a browser (`DATABASE_URL=postgres://… pytest -m browser`: the browser tests need Postgres; after `pip install -r requirements-dev.txt` and
   `playwright install chromium`).
4. `git status` — clean: no stray files, no half-done edits. If `.github/workflows/` holds a
   workflow, it passes on the branch.

Then look at it as a person would: open the page, click every card, check the phone width. A
service that starts is not a test.

## This machine

The repo: `/home/aya/volkit`. Dev server: `.venv/bin/python manage.py runserver 8099`; 8000 is
Taiga on this host, another app with its own repo and deploy; VolKit does not read it. Sign in
at `/admin/` as the superuser: VolKit's LinkedTrust client is not registered yet. The deployed
copy is `/opt/volkit` behind nginx: it is not edited by hand, a change reaches it through
`deploy/ansible/` and a pull request. `volkit-dev.sqlite3` and `.claude/` stay out of git.

## Stop and ask

- A new shared setting name, or a change to a published link shape.
- A new table holding data about people or work; a new repo, database or service; anything that
  copies another system's data.
- Anything that makes one piece require another to be running; an endpoint on another app's
  backend that does not exist yet, or a shape not agreed with that app's people.
- A change to LinkedTrust, to GovKit, or to the deploy.

Write what did not fit in the repo's own notes; do not work around it.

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
