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
| `dashboard/models.py` | The only tables: `Identity`, `App`, `NavPlace`, `DashLayout`, `OnboardingState`, `Certificate`, `Task`, `TaskClaim`, `BoardClaim`, `PointsRule`, `ClaimRule`, `CertificateRequest`, `Event`, `ShareablePost`, `PostShare`, `CompanyAsk`, `CompanyAskDraft`, `CompanyAskShare`, `DeletionRequest`, `VolunteerMilestone` |
| `dashboard/cards.py` | The rules for a card: what a dashboard file says, what shows, what is left out |
| `dashboard/views.py`, `dashboard/templatetags/` | The pages: `/`, `/d/<dashboard>/` and `/amplify/<id>/`; `element_card` renders a custom element with its `data-*` attributes |
| `dashboard/layouts.py`, `dashboard/nav.py`, `dashboard/onboarding.py`, `dashboard/tasks.py`, `dashboard/amplify.py` | The endpoints: `/api/me/layouts/<dashboard>/`, `/api/nav/`, `/api/logout/`, `/api/me/onboarding/`, `/api/tasks/`, `/api/tasks/<id>/`, `/api/tasks/<id>/claim/`, `/api/me/certificates/`, `/api/me/certificates/<slug>/request/`, `/api/certificates/requests/<id>/issue/`, `/api/amplify/`, `/api/amplify/<id>/`, `/api/amplify/<id>/share/` |
| `dashboard/events.py`, `dashboard/event_steps.py` | `/api/events/` and the five task steps of an event. An event with a step someone took is never deleted: `DELETE` switches it off (`200 {"archived": true}`), so its steps stay outside the claim limit. Changing an event never brings back a step an editor archived |
| `dashboard/cases.py`, `dashboard/team.py`, `dashboard/members.py`, `dashboard/certificates.py` | `/api/cases/`, the team card's read and write, and the certificates' endpoints |
| `dashboard/views.py` (more pages) | `/onboarding/`, `/tasks/<id>/`, `/tasks/completions/`, `/certificates/requests/`, `/people/`, `/people/progress/` |
| `dashboard/milestones.py`, `dashboard/progress.py`, `dashboard/followup.py` | `/people/progress/` (editors only): how many volunteers signed in, took a first task, finished one and came back after 30 days, the one number to watch (a first task finished within 7 days of the first sign-in), and one group of people at a time (`?group=`): those behind a number, or those who need a follow-up (the new ones to welcome within 48 hours among them). `followup.py` holds the groups; those behind a number read the number's own rule from `progress.py`. `milestones.signed_in` and `milestones.claimed` write the two dates of `VolunteerMilestone` once, from the sign-in callback and from the two claim views; `progress.numbers` counts in two queries |
| `dashboard/newcomer.py` | The home page of a person in their first days: the cards `dashboards/home.json` marks `newcomer`, and the rest when they finish a task, after 14 days, or on their own press (`POST /me/cards/`). It only reads a saved arrangement |
| `dashboard/mydata.py`, `dashboard/mydownload.py`, `dashboard/deletions.py` | "Your data": `/me/data/` (what is kept, the request to delete the account, cancelling it), `/me/data/download/` (the person's rows as JSON; `EXPORTED` and `EXCLUDED` decide every relation to the account, and a test fails on one that is in neither) and `/people/deletions/` (a superuser deletes the accounts people asked to have deleted; public LinkedTrust claims come down first when the person chose it, and a failed withdrawal deletes nothing). The admin's own delete of an account refuses the same case. `dashboard/forget.py` takes a name out of the admin's history |
| `dashboard/asks.py` | The "Ask a company to help" endpoints: `/api/asks/`, `/api/asks/<id>/`, `/api/asks/<id>/draft/`, `/api/asks/<id>/share/` |
| `dashboard/activity.py`, `dashboard/news.py` | The "What happened" endpoints: `/api/activity/mine/` (this app's own record of the person's doings) and `/api/news/` (this app's own site posts, from Ghost) |
| `dashboard/linkedtrust.py` | Publishing one public claim on LinkedTrust when staff issue a certificate, and withdrawing it when a person who asked to have their account deleted chose that; off unless `VOLKIT_LINKEDTRUST_*` are set. The only place that writes to LinkedTrust |
| `dashboard/people.py`, `/people/`, `manage.py add_people` | Adding people: one email makes an account here (`ensure_account`), an internal user in the CRM Elm reads (Odoo JSON-RPC) and a member of the one task board project (Taiga) named by `VOLKIT_TASK_BOARD_MEMBERS_PROJECT`, or the only project in `VOLKIT_TASK_BOARD_PROJECT` (with several and none named, not added to the board). Admins (`is_staff`) only; each place off when its settings are unset. The account is made here for the team card too (`dashboard/members.py`). People added together share one `Batch`: what is the same for all of them is asked once, and `/people/` starts nobody after `PAGE_BUDGET` (20 s; gunicorn kills a request at 30) and puts who is left back in the box; the command has no limit. `manage.py sync_admins` takes admin away from people `VOLKIT_ADMIN_EMAILS` no longer names |
| `dashboard/board.py` | The task board's work, read from Taiga: the listed projects, tasks and user stories, the strict projection, the time budget and the cache, and `board_item()`, one fresh read of one item. The only place that talks to the board |
| `dashboard/expiry.py` | How long an unfinished claim is held, and letting go of those that ran out |
| `dashboard/boardclaims.py` | A volunteer's claim on a board item: `POST /api/board-claims/`, `POST /api/board-claims/<id>/done/`, `DELETE /api/board-claims/<id>/` |
| `dashboard/staffpages.py`, `dashboard/templates/dashboard/_staff_nav.html` | The staff pages, written once (label, URL name, who is offered it): the account menu's "For editors" links (`nav.links_for`) and the row of links on each staff page read it. Links grant nothing; each page checks the person |
| `dashboard/navtools.py` | The places in the nav bar: the tools, each from a setting or from the onboarding guide's own URL |
| `dashboard/notifications.py` | The bell in the nav bar: `/api/me/notifications/` and `/api/me/notifications/seen/`. The list is worked out from existing rows on each read (a certificate issued or turned down in the last 30 days, a claim on its last day, an event within 24 hours) and nothing is stored but `OnboardingState.notifications_seen_at`; a read writes nothing and calls no other system. `/api/nav/` carries `me.unread` from the same function |
| `dashboard/footer.py` | The places in the page's footer: the nav places, each with an address a browser follows, the site's own pages (`VOLKIT_ABOUT_URL`, `VOLKIT_PRIVACY_URL`), and where a signed-in person says what went wrong (`VOLKIT_FEEDBACK_URL`) |
| `dashboard/auth.py`, `dashboard/session.py`, `dashboard/security.py` | LinkedTrust sign-in, linking an account only by a verified, unique email (an unverified one is never stored; a verified one changed at LinkedTrust replaces the old at the next sign-in, unless another account has it); an email in `VOLKIT_ADMIN_EMAILS`, verified, makes the person staff and marks it (`Identity.admin_by_setting`), and taken out of the setting, a marked person loses staff at their next sign-in or by `manage.py sync_admins`, never a superuser or an admin somebody made; what the sign-in leaves in the session; `EmbedSessionAuthentication` (X-Embed, Origin), `ScriptPolicyMiddleware` (the CSP, with `form-action` this app and the sign-in only; and `Permissions-Policy`, on the admin too: a browser feature a page starts to use comes off its list) |
| `dashboard/static/session.js` | A page the browser kept and brings back with Back: hidden until `/api/me/viewer/` (`dashboard/auth.py`) says the same person is signed in, read again when not |
| `docs/privacy.md` | What is stored about people, why, for how long and who sees it, what leaves the app, and the decisions the owner has to take. A change to what is stored changes it in the same commit |
| `dashboard/backups.py` | When the nightly backup was last made, for the staff's row on the home page: the names and times of the files, never what is in them |
| `dashboard/admin.py`, `dashboard/adminsite.py` | The Django admin: each table's page, and the headings its home puts them under |
| `dashboard/context.py`, `dashboard/net.py` | The page's own facts (its name, its own origin, the cases URL); the origins, written once; `open_secret`, how a request with a secret is sent: it follows no redirect to another host; `whole_answer`, which goes around a read of another system, so an answer that breaks off is a failed read |
| `dashboard/edits.py` | Two editors on one row: a task, an event and a post go out with a `version`, and a save sent with one the row no longer has is a 409 that writes nothing |
| `dashboard/inputs.py` | What a request says, read once for every endpoint: `limit_of`, the `?limit=` of a list; `storable`, whether Postgres can keep a value that came as JSON (no NUL, no half character, no endless number), for what no serializer checks; the JSON parser, which answers 400 for a body nested too deep |
| `dashboard/logtext.py` | No email address in the log: `NoEmailFormatter`, on the one handler in `LOGGING`, takes them out of every finished line, tracebacks and libraries included. A line of our own still never names one |
| `dashboard/static/fonts.css`, `dashboard/static/fonts/` | The typeface, Commissioner (variable woff2, latin and latin-ext), served from this app; Inter and Newsreader, the faces before it, stay declared. `base.html` preloads its latin file and links `fonts.css` before `theme.css`; no request leaves the page for a font |
| `dashboard/static/embed/` | `kit.js` (the shared kit), `nav.js` (`<site-nav>`), `grid.js` (the `<dashboard-grid>` door), `volkit.js` and `volkit.css` (the cards, and their own styles), `theme.css` (`--theme-*`); `grid/` (the grid's parts, ES modules, and `grid.css` beside them, see [The grid](docs/cards.md)); `vendor/` (GridStack, third party. Do not edit) |
| `dashboard/static/css/`, `dashboard/templates/dashboard/_styles.html` | The page's own styles, one file for each card or page; `_styles.html` links them and holds their order, which the cascade reads. A new file is linked there. `500.html` links the few it needs |
| `dashboard/static/next.js`, `dashboard/static/next/` | The "Do this next" element: `next.js` is the door, its parts are ES modules in `next/`, listed at the top of the door, and `next/schema.mjs` holds the rules of its form (Zod); `dashboard/static/vendor/zod.mjs` (third party. Do not edit) |
| `dashboard/static/amplify.js`, `dashboard/static/amplify/schema.mjs` | The Amplify element (`<volkit-amplify>`, `<volkit-share>`), and the rules of its form (Zod) |
| `dashboard/static/cases.js` | The "Cases that need a voice" element (`<volkit-cases>`) |
| `dashboard/static/asks.js`, `dashboard/static/ask/schema.mjs` | The "Ask a company to help" element (`<volkit-company-ask>`), and the rules of its form (Zod) |
| `dashboard/static/activity.js` | The "What happened" elements (`<volkit-news>`, `<volkit-my-activity>`): the groups, the times, and the merge with the other apps' components |
| `dashboard/templates/dashboard/` | `base.html`, `landing.html`, `login.html`, `dashboard.html`, `next.html`, `cases.html`, `amplify.html`, `amplify_post.html`, `activity.html`, `activity_all.html`, `_pager.html` (the staff lists' pages), `cards/` |
| `dashboard/templates/dashboard/_footer.html` | The page's footer: what the page is, and the places it goes to |
| `dashboard/templates/403.html` | The page a refused person gets (`PermissionDenied`): the nav, the footer, one sentence that the page is for the team's editors, and "Back to the dashboard". Nothing of what the page holds. A staff page refuses by raising `PermissionDenied`; an `/api/` endpoint keeps its JSON |
| `dashboard/templates/403_csrf.html` | The page for a form whose token is not this session's (the page was open while the person signed in again): it was not sent, and how to send it. Django finds it by its name |
| `dashboard/errors.py`, `dashboard/templates/404.html`, `dashboard/templates/500.html` | A page that is not there and a page that failed: the site's own page for a person, Django's short answer for an address under `/api/`. `500.html` stands on its own: no context, no database, no static manifest |
| `dashboards/home.json` | The cards of the home dashboard, in default order |
| `dashboards/activity.json` | The cards of the "What happened" page (`/d/activity/`) |
| `ghost/` | Ghost Content API (team posts) and Admin API (the person's own drafts); `/api/articles/team/`, `/api/articles/mine/` |
| `deploy/` | The ansible deploy, run on the server itself (`example-vars.yml` is the template for `vars.yml`, never committed); `seed.json` holds the apps and nav places a fresh deploy gets. Rows that exist are never changed. `backup-volkit.py` makes every copy of the database: before a migration (the last 10) and every night by `volkit-backup.timer` (`nightly-*.dump`, the last 14), on this server only. The deploy also runs `sync_admins`, and `clearsessions`, whose failure is passed over |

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
  place that writes there), and a superuser deleting the account of a person who chose it first withdraws those claims. Claims are public, so nothing about a person goes in one but their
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
- Pages are Django templates; there is no build step for CSS or JS: `css/` and
  `embed/theme.css` are served as they are.

## The external systems

Ghost holds the articles; VolKit reads them and copies nothing.

- `ghost/client.py` is the only place that talks to Ghost, and the one place that checks what it
  answers: a post that cannot be read is left out and counted in the log, and an answer that is not
  posts is a `GhostAnswerError` (a `ValueError`), a failed read like any other. It stays out of the
  views. A request with the Admin token goes through `open_secret`; a redirect to another host is an error.
- Team posts: the Content API, the newest four, cached five minutes. Own posts: the Admin API,
  matched by email, never cached, and only when the sign-in said the email is verified.
- Ghost unset: `/api/articles/...` answers `404`. Ghost down: `503`, and the card says it cannot be loaded. A request
  to Ghost times out after five seconds, and a failed read of the Content API is kept for
  30 seconds (both reads share it), and so is an Admin read Ghost did not answer, so a dead Ghost costs one wait, not one per page; the Admin key is `id:secret`, its token HS256, five
  minutes. The cases app has its own sign-in; its card is a link until VolKit knows its URL.

The task board (Taiga) is reached in two ways, and each has its own secret. They are
different things, both are wanted, and unsetting one does not unset the other.

- `VOLKIT_TASK_BOARD_AUTH` is an `Authorization` header for a project admin on the board's
  own API. It writes a membership straight to Taiga (`POST /api/v1/memberships`).
  `dashboard/people.py` uses it.
- `VOLKIT_TASK_BOARD_TOKEN` is a shared secret sent as `X-Volkit-Token`, and the board does
  the writing (`POST /api/v1/team/members`). `dashboard/members.py` uses it.

## The frontend components

- `dashboard/static/embed/*.js` is vanilla JavaScript: no framework, no build step, no shadow
  DOM. A component takes its styling from the page, by tag name, and a published one brings its
  own stylesheet with it: `volkit.js` loads `volkit.css`, so a card looks the same anywhere.
- A component is a custom element. It gets `data-up` (its backend), `data-app` (the app's
  page), and whatever `attrs` the dashboard file adds. The grid is the one with parts, in
  `dashboard/static/embed/grid/` (see [The grid](docs/cards.md)).
- A form's rules (`schema.mjs`) are fetched on the first save. A fetch that fails is said in the form,
  forgotten, and tried again under an address of its own (`?retry=N`) on the next press. A form
  in a dialog says what failed in its own `data-error="form"` line: the open dialog covers the card's.
- Build the DOM with `textContent` and `document.createElement`, never `innerHTML`.
- `kit.js` holds the shared kit: `getJSON`, `post`, `request`, `empty`, `changed`; `kit.empty(host, message)` draws the card's one quiet line. An error of a 401 carries `signedOut`, the
  sentence that says the session ended; a card says it in place of its own "try again".
- Look and feel lives in `theme.css` as `--theme-*` variables, the one place the values are
  written: a white page with white cards held by a hairline, plum ink, a deep purple bar and a
  purple accent. Commissioner for the headings and the text. The task in hand has the one coloured ground.
  The page is light by default and goes dark only when the person chooses it with the toggle
  in the nav bar; `theme.js` keeps the choice in `localStorage` (key `volkit-theme`). Only a
  page that loads no `theme.js` follows the reader's system.
- **Colours and type come from `theme.css`.** Every colour, surface, border, text, state and
  accent is a `--theme-*` variable there, and so is every size, weight, tracking and leading:
  the scale is the theme's. The files in `css/` and a component's styles name the variable,
  never a hex, an rgba or a size.
  The type scale is `--theme-size-*`, one step per job, and it is a ladder: the steps go
  down. The spacing scale is `--theme-space-*`; the widths, the hairlines, the focus ring
  and the durations have their own names. A test holds the files in `css/` to that: they write
  no size of their own (a media or a container query takes no `var()`, so those are the exceptions).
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
  bar and the footer are the way between the apps and stay in the tab, except the footer's
  "Had a problem? Tell us": the page the person is stuck on stays open. Another app's component keeps its own
  links. Where an address may be either, the file's `away()` decides by the origin.
- A card that cannot be shown keeps its place and says it is not set up, and the reason is
  logged; only a nameless entry or a part inside a section is left out. Never show it broken.
  Another app's card carries a line that shows if the component hides itself or never loads.

## The cards and the pages

What each card and page does, and the rules that hold there, are in [docs/cards.md](docs/cards.md),
a section for each. **Read a card's section before you change it, and keep it true in the same
commit.** It covers: "Your team", "Do this next", A task's own page, The certificates, The way into the control dashboard, Amplify, "Ask a company to help", "Cases that need a voice", "What happened", The nav bar, Your data, The page's footer, The grid, The page coming in, The first days, The page's columns, The guided tour.

## Security and data safety

- **Zero XSS.** Dynamic data reaches the page through `textContent` and
  `document.createElement`, never `innerHTML` or `insertAdjacentHTML`.
- **No secrets in the code.** API keys, hostnames and credentials come from the environment
  through `config/settings.py`; every new setting is added to `.env.example`.
- **Keep the checks between pieces.** CSRF protection; `credentials: 'include'` on cross-origin
  fetches; an explicit permission class on every `/api/` endpoint (`IsAuthenticated` unless the
  endpoint is public). A write from another origin needs `X-Embed: 1` and an `Origin` in
  `EMBED_ORIGINS`; refusals are logged.
- **The repository is public.** No internal address or VM number in it; `tests/test_public_text.py` checks.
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
   CI runs on a pull request and on `main`, its parts side by side; `checks` passes when all of them did.
   It also runs the suite on Postgres (`DATABASE_URL=postgres://… pytest`, then `pytest -m concurrency`)
   and in a browser (`DATABASE_URL=postgres://… pytest -m browser`: the browser tests need Postgres; after `pip install -r requirements-dev.txt` and
   `playwright install chromium`).
   The browser tests hold the accessibility checks (`tests/browser/test_accessibility.py`): axe on every
   page and on what opens over it, light and dark, wide and phone, then the keyboard's way through, a page
   at 400%, wider text spacing and less motion. A new page goes in its `PAGES`, a new dialog or menu in
   `STATES`. A finding is fixed in the page; there is no list of exceptions.
4. `ruff check .` — error rules only (`ruff.toml`), the version pinned in `requirements-dev.txt`.
5. `git status` — clean: no stray files, no half-done edits. If `.github/workflows/` holds a
   workflow, it passes on the pull request.

`.github/workflows/audit.yml` checks `requirements.txt` for known vulnerabilities weekly and when it
changes. It is not part of CI, so an advisory never holds back a deploy. `watch.yml` opens the live front
page every 15 minutes; a run that fails is the alarm that the site is down. Every action in a workflow is
pinned to a commit.

Then look at it as a person would: open the page, click every card, check the phone width. A
service that starts is not a test.

## This machine

The repo: `/home/aya/volkit`. Dev server: `.venv/bin/python manage.py runserver 8099`; 8000 is
Taiga on this host, another app with its own repo and deploy; VolKit does not read it. Sign in
at `/admin/` as the superuser when `.env` holds no LinkedTrust client. The deployed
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
