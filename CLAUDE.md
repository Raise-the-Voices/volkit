# VolKit — working rules

Read [AGENTS.md](AGENTS.md) first: this app's rules, and
[baobab's AGENTS.md](https://github.com/Cooperation-org/baobab/blob/main/AGENTS.md), its checks
on a diff. This file adds the engineering workflow and the quality standards below. AGENTS.md
and CONTRACT.md say what the product is; this file says how the work is done here.

## What this is

VolKit is the Raise the Voices volunteer dashboard: one page, what is next for me. A dashboard
app: sign-in, a nav bar, and dashboards of web components from other apps, each person
arranging their own. It holds no permissions and no list of members: each app's backend
decides what the viewer sees. Its tables are in `dashboard/models.py`; adding another needs the
project owner's OK. Pages load no inline script: the Content-Security-Policy allows this app
and its apps' web components files only.

It grows by cards, not by pages: a card is a component another app ships, and VolKit arranges
it. It copies no data. A record another system owns is shown there, and VolKit links to it by
URL.

## Where things are

| Path | What |
|---|---|
| `config/settings.py` | Every value from the environment (django-environ). `.env` is read at startup, except under tests |
| `config/settings_test.py` | Tests: SQLite in memory, fixed values, no `.env`, no Postgres |
| `config/urls.py` | The routes. Each module keeps its own `urls` list, included under `/api/` |
| `dashboard/models.py` | The only tables: `Identity`, `App`, `NavPlace`, `DashLayout` |
| `dashboard/api.py` | `/api/nav/`, `/api/logout/`, `/api/me/layouts/<dashboard>/` |
| `dashboard/views.py` | The pages: `/` and `/d/<dashboard>/`. Builds the cards from `dashboards/*.json` |
| `dashboard/auth.py` | LinkedTrust sign-in. Links an existing account only by a verified, unique email |
| `dashboard/security.py` | `EmbedSessionAuthentication` (X-Embed, Origin), `ScriptPolicyMiddleware` (CSP) |
| `dashboard/templatetags/dashboard_tags.py` | `element_card`: a custom element with its `data-*` attributes |
| `dashboard/static/embed/` | `kit.js` (the shared kit), `nav.js` (`<site-nav>`), `grid.js` (the `<dashboard-grid>` door), `volkit.js` (the cards), `theme.css` (`--theme-*`) |
| `dashboard/static/embed/grid/` | The grid's parts, ES modules: `element.js`, `state.js`, `api.js`, `toolbar.js`, `add-menu.js`, `tabs.js`, `card.js`, `watchers.js`, `dom.js`, `styles.js`, `grid.css` |
| `dashboard/static/embed/vendor/` | GridStack, third party. Do not edit |
| `dashboard/templates/dashboard/` | `base.html`, `landing.html`, `login.html`, `dashboard.html`, `cards/` |
| `dashboards/home.json` | The cards of the home dashboard, in default order |
| `ghost/client.py` | Ghost Content API (team posts) and Admin API (the person's own drafts) |
| `ghost/views.py` | `/api/articles/team/`, `/api/articles/mine/` |
| `tests/` | pytest. `pytest.ini` names the settings the tests use |
| `deploy/ansible/` | The deploy, run on the server itself. `example-vars.yml` is the template for `vars.yml`, never committed |
| `deploy/seed.json` | The apps and nav places a fresh deploy gets. Rows that exist are never changed |
| `docs/` | `evolving-volkit.md` (patterns, state), `volunteer-goals-brief.md` (the product brief) |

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
without an OIDC client: sign in at `/admin/` as the superuser, then open `/`.

The Ghost keys and the cases URL are optional: unset means that card is off, not an error.

## Product rules that hold here

From baobab, as checks on a diff:

- **One home per fact.** Before adding a model, name the system that owns the fact (contacts:
  the CRM; tasks: Taiga). If it is another system, link to it by URL; do not copy it here.
- **Backends do not call each other.** No client for another backend in a backend. VolKit reads
  Ghost, an existing system outside the dashboard family, and copies nothing: a title, a link,
  a status.
- **Access comes from the sign-in**, checked by this backend on its own data, every request.
  Never grant access from a mapping of accounts between systems. `data-*` attributes are
  never a permission.
- **A web component talks only to its own backend**, given as `data-up`. No hostname in the
  file.
- **No shared code between pieces.** `embed/kit.js` is copied, not imported.
- **Unset setting means off**, never an error.
- **Sign-in** with `django-linkedtrust-auth`. No password path. No token where page JavaScript
  can read it. Link to an existing account by email only when verified and unique.
- **Writes** need `X-Embed: 1` and an `Origin` in `EMBED_ORIGINS`. Refusals are logged.
- **A card with nothing to show hides.** No "Loading…", no "Sign in to see this", no sample
  data. No sensitive record in a component: the cases app keeps the records, VolKit shows
  counts.
- **A person's layout is theirs.** Code never rewrites it.
- **Published links never change.** The URL shapes are listed in the README under "Links".

## Django and DRF

- Run things through the project virtualenv: `.venv/bin/python`, `.venv/bin/pytest`.
- PEP 8: four spaces, `snake_case` for functions and variables, `PascalCase` for classes. Type
  hints on new functions where they help.
- Validate everything that comes in: DRF serializers, or explicit checks where there is no
  serializer. Watch for N+1 queries: `select_related`, `prefetch_related`.
- A model change ships with a migration and a test.
- A view module ends with its own `urls` list; `config/urls.py` includes it. Keep it that way:
  an app's API surface stays inside the app.
- `dashboard/models.py` is the only file with tables. A new table, repo, database or service
  needs the project owner's OK.
- Settings come from the environment through `config/settings.py`. Every new setting is added
  to `.env.example` too.
- Pages are Django templates; there is no build step for CSS or JS. `dashboard.css` and
  `embed/theme.css` are served as they are.

## The external systems

Ghost holds the articles; VolKit reads them and copies nothing.

- `ghost/client.py` is the only place that talks to Ghost. It stays out of the views.
- Team posts: the Content API, the newest four, cached five minutes.
- Own posts: the Admin API, matched by email, never cached, and only when the sign-in said
  the email is verified.
- Ghost unset, or Ghost down: `/api/articles/...` answers `404` and the card hides. The
  dashboard still works.
- A request to Ghost times out after five seconds. The Admin key is `id:secret`; the token it
  signs is HS256 and lasts five minutes.
- The cases app has its own sign-in; its card is a link until VolKit knows its URL.

## The frontend components

- `dashboard/static/embed/*.js` is vanilla JavaScript: no framework, no build step, no shadow
  DOM. A component takes its styling from the page, by tag name.
- A component is a custom element. It gets `data-up` (its backend), `data-app` (the app's
  page), and whatever `attrs` the dashboard file adds.
- The grid is the one component with parts: `dashboard/static/embed/grid/` holds them, as ES
  modules. `dashboard/static/embed/grid.js` loads them and stays one file, because another
  app mounts the grid with one script tag.
- Build the DOM with `textContent` and `document.createElement`. Never `innerHTML` or
  `insertAdjacentHTML` with data.
- A component hides itself when there is nothing to show. `kit.hide(host)` does it.
- `kit.js` holds the shared kit: `getJSON`, `post`, `hide`, `changed`. It is copied into
  another app's repo, never imported.
- Look and feel lives in `theme.css` as `--theme-*` variables. The palette and the type are
  the RTV volunteer dashboard mock's (Taiga `#1`): PT Sans, teal accent `#25646a`, a hairline
  between things, a soft shadow under a card, dark mode with the reader's system.
- `dashboards/home.json` is the card list: `template`, or `tag` with `app` or `script`. `w` is
  the width out of 12. `requires` names a setting; the card shows only while it is set.
- One slot per topic, one implementation per slot: a link now, an app's component later. The
  change is that card's `template` becoming `app` and `tag`. Slots sit in the order a person
  reads them, and that order is a coordinator's call.
- The link a card points at is the one the system that owns the record uses. Keep its shape.
- A card that cannot be shown is left out and the reason logged. Never show it broken.

## The grid

`dashboard/static/embed/grid.js` stays one file and one plain script: another app mounts the
grid with one script tag, and that URL is a published shape. It loads the parts in `grid/`,
which are ES modules reached only through it. A part is not a published link.
One part, one job: the element (`element.js`), the arrangement (`state.js`), the server
(`api.js`), the controls (`toolbar.js`, `add-menu.js`, `tabs.js`), the card's heading
(`card.js`), the watching (`watchers.js`), the DOM (`dom.js`), the styles (`styles.js`).
A part that does two jobs is two parts. The door's comment lists them and is kept true.
`grid/grid.css` sits beside the parts; the page links it. `styles.js` keeps a copy of the
layout rules for a page that loads only the script, and the copy must not drift from the
stylesheet. A test holds them to that.
The grid reads a person's arrangement and saves what the person did. It never rewrites it.

## Security and data safety

- **Zero XSS.** Dynamic data reaches the page through `textContent` and
  `document.createElement`. Never `innerHTML` or `insertAdjacentHTML` with untrusted content.
- **No secrets in the code.** API keys, hostnames and credentials come from the environment
  through `config/settings.py`. Every new setting is added to `.env.example`.
- **Keep the checks between pieces.** CSRF protection; `credentials: 'include'` on
  cross-origin fetches; an explicit permission class on every `/api/` endpoint
  (`IsAuthenticated` by default, `AllowAny` only where the endpoint is public). A write from
  another origin needs `X-Embed: 1` and an `Origin` in `EMBED_ORIGINS`; refusals are logged.
- **No secret where page JavaScript can read it.** No token in a `data-*` attribute, no key in
  a script file.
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
- **One commit per logical step**, atomic, Conventional Commits.
- **Authorship is the user's alone.** No `Co-Authored-By:` trailer, no AI attribution of any
  kind, in commit messages or PR descriptions.
- **One PR per finished feature**, opened when the whole feature works and is verified.
  Description: Summary, Changes, Testing. Never for half-finished work.
- **Merge with a merge commit** once the tests and the CI checks pass. Never squash, never
  rebase-merge.

Branch prefixes:

| Prefix | For |
|---|---|
| `feat/` | New behaviour for a person |
| `fix/` | A bug |
| `refactor/` | Code changed, behaviour not |
| `docs/` | Docs only |
| `chore/` | Tooling, dependencies, CI, deploy |

Branch name: the prefix, then the task in the imperative, lowercase, with dashes:
`feat/ghost-admin-key`, `fix/card-width-on-phones`. One task per branch.

Commit message: `<type>: <subject>`, subject in the imperative, under 72 characters. Types:
`feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `build`, `ci`. The body says why, not what
the diff already says.

PR title: the same subject. PR body: Summary, Changes, Testing. Merge: a merge commit, so the
branch's commits stay readable. `git merge --no-ff <branch>` on `main`, or "Create a pull
request" then "Merge pull request" on GitHub.

## Verification gate

Before a task or a PR is called done:

1. `.venv/bin/pytest` — the whole suite, passing.
2. `node --check dashboard/static/embed/*.js` — the components parse. The grid's parts are
   ES modules: `node --check --input-type=module < dashboard/static/embed/grid/<part>.js`.
3. `git status` — clean: no stray files, no half-done edits.
4. If `.github/workflows/` holds a workflow: it passes on the branch.

Then look at it as a person would: open the page, click every card, check the phone width. A
service that starts is not a test.

## This machine

The repo: `/home/aya/volkit`. Dev server: `.venv/bin/python manage.py runserver 8099`; 8000 is
Taiga on this host. Sign in at `/admin/` as the superuser: VolKit's LinkedTrust client is not
registered yet.
The deployed copy is `/opt/volkit` behind nginx. It is not edited by hand; a change reaches it
through `deploy/ansible/` and a pull request.
Taiga runs on this host as well. It is another app: its own repo, its own deploy. VolKit does
not read it.
`volkit-dev.sqlite3` and `.claude/` stay out of git.

## Stop and ask

- A new shared setting name, or a change to a published link shape.
- A new table holding data about people or work.
- Anything that makes one piece require another to be running.
- A new repo, database or service; anything that copies another system's data.
- An endpoint on another app's backend that does not exist yet, or a shape not agreed with
  that app's people.
- A change to LinkedTrust, to GovKit, or to the deploy.

Write what did not fit in the repo's own notes; do not work around it.
