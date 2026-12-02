# VolKit — working rules

Read [AGENTS.md](AGENTS.md) first: this app's rules, and
[baobab's AGENTS.md](https://github.com/Cooperation-org/baobab/blob/main/AGENTS.md), its checks
on a diff. This file adds the engineering workflow and the quality standards below. AGENTS.md
and CONTRACT.md say what the product is; this file says how the work is done.

## The app in short

VolKit is a dashboard app: sign-in, a nav bar, and dashboards of web components from other
apps, each person arranging their own. It holds no permissions and no list of members: each
app's backend decides what the viewer sees. Its tables are in `dashboard/models.py`; adding
another needs the project owner's OK. Pages load no inline script: the Content-Security-Policy
allows this app and its apps' web components files only.

Baobab's checks that hold here: one home per fact (do not copy another system's data); access
comes from the sign-in, checked by this backend on its own data, every request; a web
component talks only to its own backend, given as `data-up`, no hostname in the file; an unset
setting means off, never an error; a card with nothing to show hides (no "Loading…", no sample
data); a person's layout is theirs, code never rewrites it; published link shapes never change
(list them in the README under "Links").

## Git and GitHub

- **Never commit to `main`.** Every task gets its own branch: `feat/...`, `fix/...`,
  `refactor/...`.
- **One commit per logical step**, atomic, Conventional Commits: `feat:`, `fix:`, `refactor:`,
  `test:`, `docs:`.
- **Authorship is the user's alone.** No `Co-Authored-By:` trailer, no AI attribution of any
  kind, in commit messages or PR descriptions.
- **One PR per finished feature**, opened when the whole feature works and is verified.
  Description: Summary, Changes, Testing. Never for half-finished work.
- **Merge with a merge commit** once the tests and the CI checks pass. Never squash, never
  rebase-merge.

## Python, Django, DRF

- Run things through the project virtualenv: `.venv/bin/python`, `.venv/bin/pytest`.
- PEP 8: four spaces, `snake_case` for functions and variables, `PascalCase` for classes. Type
  hints on new functions where they help.
- Validate everything that comes in: DRF serializers, or explicit checks where there is no
  serializer. Watch for N+1 queries: `select_related`, `prefetch_related`.
- A model change ships with a migration and a test.

## Architecture and frontend

- **Aggregator, graceful degradation.** An external system's client is its own module, kept out
  of the views (`ghost/client.py` beside `ghost/views.py`). An optional integration that is not
  configured answers `404`: the card hides, the dashboard still works.
- **Embeddable components stay plain.** `dashboard/static/embed/*.js` is vanilla JavaScript:
  no framework, no build step, no shadow DOM. Style them from the host page by tag name.
- **Separate concerns.** Presentation in `*.css` and the `--theme-*` variables; state, API and
  layout logic on its own; reusable DOM builders as small functions. Modular, not one file
  that does everything.

## Security and data safety

- **Zero XSS.** Dynamic data reaches the page through `textContent` and `document.createElement`.
  Never `innerHTML` or `insertAdjacentHTML` with untrusted content.
- **No secrets in the code.** API keys, hostnames and credentials come from the environment
  through `config/settings.py`. Every new setting is added to `.env.example`.
- **Keep the checks between pieces.** CSRF protection; `credentials: 'include'` on cross-origin
  fetches; an explicit permission class on every `/api/` endpoint (`IsAuthenticated` by default,
  `AllowAny` only where the endpoint is public). A write from another origin needs
  `X-Embed: 1` and an `Origin` in `EMBED_ORIGINS`; refusals are logged.

## Verification gate

Before a task or a PR is called done:

1. `.venv/bin/pytest` — the whole suite, passing.
2. `node --check dashboard/static/embed/*.js` — the components parse.
3. `git status` — clean: no stray files, no half-done edits.
