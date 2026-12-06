# VolKit: architecture audit and cleanup plan

Written 2026-12-04 against branch `feat/getting-started-card` (0b7d4f6). Baseline: `.venv/bin/pytest` → 47 passed.

Every claim below was read in the code. Line numbers are from that commit. The audit is
unchanged; what was done with it is at the top.

## Decisions taken (2026-12-04)

| | Decision |
|---|---|
| D1 | `embed/theme.css` keeps its URL. The work is on using the `--theme-*` tokens consistently, not on moving the file. |
| D2 | `dashboard/templates/dashboard/cards/apps.html` is deleted: no dashboard names it. |
| D3 | The published cards carry their own styles, with theme fallbacks, rather than relying on `dashboard.css`. The count stays in the host page's card header. |
| D4 | `grid/element.js` is left whole. `models.py` stays one file, `grid.js` stays one entry file, `grid/state.js` and `grid/api.js` stay as they are, and the `dashboards/*.json` format does not change. |

## What was done

Branch `refactor/cleanup-full`, on top of `feat/type-hierarchy` (the type scale). The work was
done in a second worktree, so the branch never touched the checkout another session was
writing in. `.venv/bin/pytest` → 64 passed.

| Commit | What |
|---|---|
| `2ef4f3c` | One resource per view module: `dashboard/layouts.py`, `dashboard/nav.py`; `dashboard/api.py` gone; the unreachable `/auth/logout/` gone. |
| `87d85ba` | The facts a sign-in leaves in the session: `dashboard/session.py`; the Ghost adapter no longer reaches into `dashboard.auth`. |
| `fef18a8` | One origin string for this app's own address: `dashboard/context.py`; `config/context.py` gone. |
| `44575ab` | The people a test acts on, written once: `tests/conftest.py`. |
| `257597c` | One place for an origin: `dashboard/net.py` — the app's own, and a URL's. |
| `d43a546` | The rules for a card, in one module: `dashboard/cards.py`; `dashboard/views.py` is the pages alone. |
| `3265f02` | The page's own facts, in one context: `dashboard/context.py`. The four places that built the app's own origin become one. |
| `4d976ea` | The dead card template is gone: `cards/apps.html`; the README's example no longer shows it. |
| `4cb5ff9` | The cards carry their own styles: `dashboard/static/embed/volkit.css`; `volkit.js` loads it; `dashboard.css` keeps the page's chrome. |
| `6484d58` | Only Ghost being down hides the card: `ghost/views.py` catches what a failure looks like, not a mistake of ours. |
| `343463e` | A test file per area of the app: `test_ghost.py`, `test_api.py`, `test_auth.py`. |
| `9ac6c23` | The boundaries, as tests: `tests/test_structure.py` — every path a module lists is served, every API view says who may call it, one file holds the tables, a component names no host. |
| `0f36373` | The repo map, kept short: `CLAUDE.md` at 203 lines, naming the new modules. |
| (deploy) | The deploy example names `volkit_embed_origins`. |

What the suite covers now that it did not before: the stylesheet a published card brings with
it (`tests/test_volkit.py`), and the boundaries above (`tests/test_structure.py`).

## What was left, and why

- **The theme's unused tokens stay** (`--theme-cat-0`…`--theme-cat-5`, `--theme-warn`,
  `--theme-font-mono`, M16). `nav.js`, `grid.css` and `volkit.css` each carry the theme's
  values for a page that loads no `theme.css`; dropping a token means touching three
  published files for no gain now. A card that needs a category colour brings it back.
- **`grid/element.js` stays whole** (D4, M18). The grid is published and tested.
- **`docs/evolving-volkit.md` did not change** (M20). The question it would answer — where a
  shipped JSON file lives — has two answers today: `dashboards/home.json` at the repo root,
  `dashboard/onboarding.json` inside the app. That is a decision to make, not a line to add.

---

## 1. `dashboard/` — the Python app

### M1. The card rules live in `views.py`

`dashboard/views.py` does four jobs:

| Job | Where |
|---|---|
| read a dashboard file | `load_dashboard()` — `views.py:38` |
| decide what a card is and when it can be shown | `build_card()` — `views.py:45` |
| render the pages | `home()`, `dashboard()` — `views.py:32`, `:76` |
| supply a template context | `site()` — `views.py:28` |

`build_card` is the rule engine of the dashboard format: tag names, `data-*` attribute names, `template`/`app`/`script`, the origin check. It is data-shape policy sitting in a module named "views". The onboarding card will add to exactly this rule set.

### M2. `dashboard/api.py` holds three unrelated resources

`LayoutView` (the person's arrangement, `api.py:16`), `NavView` (what `<site-nav>` shows, `api.py:37`), `LogoutView` (sign out, `api.py:54`) — one `urls` list, `api.py:62`.

The codebase already has the better convention: `dashboard/onboarding.py:91` and `ghost/views.py:51` each end with their own `urls` list, and `config/urls.py:15-17` includes each separately. `api.py` is the one module that breaks it.

### M3. Two sign-out endpoints

`dashboard/auth.py:48` `logout_view` — POST, then a redirect to `/`. Registered at `config/urls.py:12`.
`dashboard/api.py:54` `LogoutView` — POST, answers 204. Registered at `config/urls.py:16`.

`nav.js:122` (a published component) calls `/api/logout/`. Nothing in the repo links to `/auth/logout/`. Two implementations of the same act, one reachable and one not.

### M4. `dashboard/security.py` holds three unrelated things

- `EmbedSessionAuthentication` — a DRF authentication class (`security.py:12`)
- `ScriptPolicyMiddleware` — a Django middleware (`security.py:34`)
- `origin(url)` — a plain URL helper (`security.py:49`), imported by the card builder at `views.py:20`

`origin()` is not a security check. It answers "which origin is this URL on", and both the card builder and the CSP need that answer.

### M5. `auth.py` and `security.py` cannot be told apart by name

`auth.py` is sign-in (OIDC). `security.py` is "the checks between pieces" (CSRF, CSP, origin). A reader has to open both to learn which is which.

### M6. The app's own origin is built in four places

| Where | Line |
|---|---|
| `dashboard/templatetags/dashboard_tags.py` | `:17` |
| `dashboard/templates/dashboard/base.html` | `:13` |
| `dashboard/templates/dashboard/dashboard.html` | `:7` |
| `dashboard/security.py` (comparing the `Origin` header) | `:27` |

All four are `request.scheme + "://" + request.get_host()`. `request.scheme` depends on `X-Forwarded-Proto` reaching Django. The nginx template hardcodes it (`deploy/ansible/templates/nginx.conf.j2:8`), so it works today; if that header is ever dropped, all four flip to `http://` at once and every card points at the wrong origin.

### M7. Two context processors, in two different apps, for two strings

- `dashboard/views.py:28` `site()` → `site_name`
- `config/context.py:4` `volkit()` → `volkit_cases_url`, used by exactly one template (`dashboard/templates/dashboard/cards/cases.html:1`)

`config/context.py` is the dashboard app's own context, living in `config/` because of where it was written.

### M8. `ghost/views.py:11` reaches into `dashboard.auth`

`from dashboard.auth import EMAIL_VERIFIED`. The Ghost adapter depends on a constant in the sign-in module. `tests/test_volkit.py:7` does the same.

### M9. `dashboard/management/commands/seed_places.py:8` uses an absolute import

`from dashboard.models import App, NavPlace`. Every other module in the app uses relative imports (`from .models import ...`).

### M10. `dashboard/apps.py` names its config `FrameConfig`

`apps.py:4`. A leftover name from the copier template; nothing references it. Django auto-discovers it as the app's only config, so `name = "dashboard"` is what matters.

### M11. `ghost/views.py:25` catches too much

`answer()` wraps the fetch in `except Exception` and answers 404. The intent — Ghost is down, the card hides — is right. But the catch also swallows a bug in our own field mapping (`ghost/client.py:37`, `:62`) and turns it into a silently missing card. The failures that mean "Ghost is down" are `OSError` (which covers `URLError` and `HTTPError`) and `ValueError` (a malformed body).

### M12. `ghost/` is not what it looks like

It is in `INSTALLED_APPS` (`config/settings.py:31`) but has no models, no `apps.py`, no migrations, no templates — it is one adapter to one external system (Ghost), two modules. It sits at the repo root beside `dashboard/` and `config/`, which reads as "a peer app".

---

## 2. `static/` and `static/embed/`

### M13. `embed/` does not mean one thing

`dashboard/static/embed/` holds:

| File | What it is |
|---|---|
| `nav.js`, `grid.js`, `volkit.js` | published: other apps load them |
| `kit.js` | the shared kit, copied per app (not imported — `kit.js:1-4`) |
| `theme.css` | VolKit's own look |
| `grid/` | the grid's parts and its stylesheet |
| `vendor/` | GridStack, third party |

`dashboard/static/dashboard.css` is also VolKit's own look, and it is outside `embed/`. So VolKit's own appearance is split across two roots, one of which is named as if it were for others to load.

### M14. The published cards depend on classes defined in a private stylesheet

`dashboard/static/embed/volkit.js:100` writes `className = 'badge'`. `.badge` is defined only in `dashboard/static/dashboard.css:26`.
`volkit.js:193` looks for `.card-header`. Defined only in `dashboard.css:15`.
The whole getting-started style — `.gs-list`, `.gs-step`, `.gs-box`, `.gs-seal`, `.gs-cert`, `.gs-guide` — is in `dashboard.css:32-55`.

Another app that loads `/static/embed/volkit.js` gets unstyled cards: no badge, no checkbox, no certificate row. The grid solved this properly: `grid/grid.css` sits beside the grid's parts and the page links it (`dashboard/templates/dashboard/dashboard.html:4`).

### M15. A published component writes into the host page's card header

`volkit.js:190` `countIn()` reaches out of its own element, finds the enclosing `.card`, and appends a `.gs-count` span into the host page's `.card-header`. The card heading is rendered by the page (`dashboard/templates/dashboard/dashboard.html:10-12`), so the component and the page both own that region.

### M16. `theme.css` carries eight tokens nothing uses

`--theme-cat-0` … `--theme-cat-5`, `--theme-warn`, `--theme-font-mono`. Verified: no other file in the repo names them.

### M17. The theme's values are written down in three places

`theme.css` (the source), the inline CSS string in `nav.js:26-43`, and the `var()` fallbacks in `grid/grid.css:7-42`.

This is the documented exception — a published component carries the theme's values for a page that loads no `theme.css` — and `tests/test_theme.py:112` holds the copies together. It is not a bug. It is three copies of about eleven values, guarded by 149 lines of CSS-parsing test code. Worth knowing the cost before adding a token.

### M18. `grid/element.js` does more than the door says

The door's comment (`grid.js:12-22`) says `element.js` is "the element: what it shows and when". The file also owns the save flow (`element.js:261`), the reset and undo flow (`:307`), the view switch (`:329`), the tab rendering (`:339`) and the add-card list (`:296`). The parts around it are clean: `state.js` knows no DOM, `api.js` knows no DOM.

### M19. `grid/api.js` repeats `kit.js`'s fetch shape

`kit.js:21`/`:30` and `grid/api.js:19`/`:37`/`:47` both send `credentials: 'include'` and `X-Embed: 1`. Structural, not accidental: `kit.js` is an IIFE that registers on `window.embedKits`, so it cannot be imported as a module. Leave it; it needs a comment saying so.

---

## 3. `dashboards/`, `deploy/`, docs

### M20. Two kinds of shipped JSON, two different homes

`dashboards/home.json` — the dashboard format — is at the repo root, read via `settings.BASE_DIR / "dashboards"` (`views.py:25`).
`dashboard/onboarding.json` — the onboarding list — is inside the app, read via `Path(__file__).parent` (`onboarding.py:19`).

Two answers to "where does a JSON file VolKit ships live?". The second one is inside a Django app that is in `INSTALLED_APPS`; the first one is not in any app at all.

### M21. `dashboards/home.json` is invisible to the app registry

It is read from the filesystem at request time, not collected, not packaged. It works because the deploy checks the repo out to `/opt/volkit/app` (`deploy/ansible/playbook.yml:35`). Fine today; it is a decision nobody has made on purpose.

### M22. `deploy/ansible/example-vars.yml` omits `volkit_embed_origins`

The playbook defines it (`playbook.yml:23`), the env template uses it (`templates/env.j2:8`), and the file a human copies to make `vars.yml` does not list it. A deployer following the example would leave the origins other apps need empty.

### M23. `dashboard/templates/dashboard/cards/apps.html` has no card pointing at it

`dashboards/home.json` uses only `cases.html`. The README example (`README.md:83`) names `apps.html`. It is a working template with no dashboard showing it.

### M24. `README.md:104` points at `COMPONENTS.md` with no link

That file is in the baobab repository, not here.

### M25. The tests repeat themselves, and their names do not match the modules

No `tests/conftest.py`. The `person` fixture is written out four times (`test_dashboard.py:16`, `test_grid.py:36`, `test_onboarding.py:15`, `test_volkit.py:13`); `other` twice; `EMBED = {...}` twice (`test_dashboard.py:11`, `test_onboarding.py:21`).

`tests/test_volkit.py` tests the Ghost adapter. `tests/test_dashboard.py` tests the views, the API, the sign-in and the card rules at once.

---

## 4. What is clean and should not be touched

- **`dashboard/models.py` stays one file.** All tables in one place is the product rule (CONTRACT.md section 8). Not splitting it.
- **`grid.js` stays one plain file.** It is a published URL; another app mounts the grid with one script tag.
- **`grid/state.js` and `grid/api.js` are already right.** No DOM, no DOM-free leaks. `grid/styles.js`'s copy of `grid.css` is the documented exception, guarded by a test.
- **`grid/grid.css` beside the parts** is the pattern the rest of `embed/` should copy (M14).
- **The `dashboards/*.json` card format** — `template` / `app` / `script`, `attrs`, `requires`, `w` — is a published shape with a test that reads the shipped files (`tests/test_dashboard_files.py`). It works.
- **`deploy/`** — the ansible playbook runs on the server, changes arrive by pull request. Apart from M22 it is fine.

---

## 5. The plan, as it was written

Each phase is one branch, one pull request, and ends with the verification gate green. Nothing in a phase changes a published link shape unless it says so.

The phases below are the plan as it was written on 2026-12-04. What shipped, and where it
differed, is in "What was done" at the top: the phases ran as one branch, `refactor/cleanup-full`,
and two of them went differently — Phase 2 dropped `/auth/logout/` instead of keeping it, and
Phase 5 left `theme.css` where it is (D1).

### Phase 0 — a safety net for the moves that follow

- `tests/conftest.py`: `person`, `other`, `EMBED` once.
- `tests/test_structure.py` (new): assert the boundaries instead of describing them.
  - every file in `dashboard/static/embed/` is listed in the README's served table;
  - no module imports another app's private module (the rule M8 breaks);
  - each `dashboard/` view module ends with its own `urls` list.
- Rename `tests/test_volkit.py` → `tests/test_ghost.py`; split `tests/test_dashboard.py` into `test_dashboard.py` (pages and cards), `test_api.py` (layout, nav, sign-out), `test_auth.py` (sign-in).

*Verifies:* `.venv/bin/pytest` still green, same 47 tests plus the new structure tests. *Risk:* none — no product code changes.

### Phase 1 — the card rules leave the view

- New `dashboard/cards.py`: `DASHBOARDS`, `load_dashboard()`, `build_card()`. It is the only place that knows what a card is.
- `dashboard/views.py` keeps `home()`, `dashboard()`, and the loop that asks `cards.py` about each card.
- The test that patches the dashboards path moves with it (`tests/test_dashboard.py:124` patches `views.DASHBOARDS` → patches `dashboard.cards.DASHBOARDS`).

*Verifies:* same tests, one line changed. *Risk:* low.

### Phase 2 — one resource per view module

- `dashboard/api.py` → `dashboard/layouts.py` (`LayoutView`), `dashboard/nav.py` (`NavView` and `LogoutView` — the nav owns signing out).
- `config/urls.py` includes each module's `urls` list, the way it already does for `onboarding` and `ghost`.
- `/auth/logout/` and `/api/logout/` both stay (both are URLs other people may have); the README's served table names both and says which is which.

*Verifies:* same tests. *Risk:* low — no URL changes.

### Phase 3 — separate security, session facts, and URL facts

- `dashboard/security.py` keeps only `EmbedSessionAuthentication` and `ScriptPolicyMiddleware`.
- New `dashboard/session.py`: `EMAIL_VERIFIED` and `email_verified(request)` — the facts sign-in puts in the session. `dashboard/auth.py` writes them; `ghost/views.py` reads them. The reach-in in M8 goes.
- New `dashboard/net.py`: `url_origin(url)` (the old `origin()`) and `app_origin(request)`.
- `dashboard/security.py` compares the `Origin` header with `app_origin(request)`.

*Verifies:* same tests. *Risk:* low.

### Phase 4 — one origin string, one context

- New `dashboard/context.py`: `site_name`, `app_origin`, `volkit_cases_url` — the app's own facts, in the app. `config/context.py` goes; `dashboard/views.py::site` goes.
- `base.html`, `dashboard.html` and `dashboard_tags.py` all use `{{ app_origin }}`. M6's four sites become one.

*Verifies:* same tests; `test_cards_from_apps_own_scripts_and_requires` already asserts the exact `data-up` string, so it covers this.

### Phase 5 — the static tree, one root per meaning

- `embed/` = files other apps load. `theme.css` moves to `dashboard/static/theme.css` next to `dashboard.css`.
- `dashboard/static/embed/volkit.css` (new): the published cards' own styles — `.badge` and the `.gs-*` rules — moved out of `dashboard.css`. `volkit.js` loads it the way `grid/styles.js` loads `grid.css` (only if the page has not already).
- `dashboard.css` keeps VolKit's own page chrome: `.card`, `.card-header`, `.card-title`, the list layout, `.btn`, `.page`.
- The card count (`countIn`, M15) — see decision D3.

*This phase changes one documented URL:* `/static/embed/theme.css` → `/static/theme.css`. Nothing live depends on it (the app has no decided host: `deploy/ansible/example-vars.yml:3`; the DNS record is missing; the OIDC client is not registered). The README's served table is updated. See decision D1.

*Verifies:* `tests/test_theme.py` covers the token names and the fallbacks; add a test that every file in `embed/` is listed in the README's served table, and that `dashboard.css` names no class that a published component writes.

### Phase 6 — the theme, only what is used

- Drop `--theme-cat-0`…`--theme-cat-5`, `--theme-warn`, `--theme-font-mono` (M16). A card that needs a category colour brings it back.
- Any token the getting-started work needs is added here, once.

*Verifies:* `tests/test_theme.py` still green.

### Phase 7 — deploy and docs

- `deploy/ansible/example-vars.yml`: add `volkit_embed_origins`.
- README: served table updated for Phase 5; `COMPONENTS.md` gets its baobab link (M24); `/auth/logout/` and `/api/logout/` both named (M3).
- `docs/evolving-volkit.md`: one line on where a shipped JSON file lives (M20), so the next person does not have to rediscover it.

### Phase 8 — `CLAUDE.md` back to ~200 lines

It is 211 now. The "Where things are" table (12 rows) repeats the tree, and the served-path table repeats the README's. Keep the rules, the boundaries and the verification gate; point at the README for the paths. Target: 185–200 lines.

---

## 6. Decisions I need

**D1 — `theme.css` moves.** `/static/embed/theme.css` becomes `/static/theme.css`. The alternative is to leave it and accept that `embed/` means both "for others" and "VolKit's own". My recommendation: move it, since nothing live reads the old URL.

**D2 — `apps.html`.** Either give it a card on a dashboard, or delete it and drop it from the README example. A template no dashboard uses is a slot waiting for a decision, and the README should not show slots that do not exist.

**D3 — the published cards' styles and the card count.** Two ways to go:
- (a) `volkit.js` ships `volkit.css` and stops reaching into the host page's card header — the count moves inside the component. Cleanest boundary; the count no longer sits beside the heading the way the mock draws it.
- (b) keep the count where the mock puts it, and make the host-page contract explicit in `volkit.js`'s header comment: the page provides `.card` and `.card-header`. Fewer moving parts; the component stays coupled to the page's card structure.

My recommendation: (a) for the styles, (b) for the count, and write the contract down in `volkit.js`. The card count is a page decoration, not a fact the component owns.

**D4 — `grid/element.js`.** Split the commands out (hide, show, reset, select, view) into their own part, or leave the grid alone until something else touches it? My recommendation: leave it. The grid is published, it is tested, and the getting-started work does not touch it. M18 is a note for later, not a job now.

---

## 7. Order, and where the getting-started work fits

```
Phase 0  safety net
Phase 1  card rules leave the view      }  the Python boundaries
Phase 2  one resource per view module    }  (low risk, no URL changes)
Phase 3  security / session / URL facts  }
Phase 4  one origin string, one context }
        ── getting-started work can start here ──
Phase 5  the static tree                }  one URL change, needs D1
Phase 6  the theme
Phase 7  deploy and docs
Phase 8  CLAUDE.md to ~200 lines
```

Phases 1–4 touch no published URL and no behaviour the tests do not already pin down. The getting-started feature can start after Phase 4, so its endpoint, its model and its component land in their final homes.

Phases 0–5, 7 and 8 are done, on `refactor/cleanup-full`. Phase 6 is not, and the getting-started
work does not wait for it: the theme's unused tokens stay, and a card that needs one brings it
back.

**What "the interactive per-user GETTING STARTED feature" adds is not clear from the repo.** `volkit-getting-started` already exists: `dashboard/onboarding.json` (4 steps), `OnboardingState` (`models.py:63`), `GET/POST /api/me/onboarding/` (`onboarding.py:66`), the card with tickable checkboxes, the count in the heading and the certificate row (`volkit.js:112-203`), and `dashboards/home.json:4` puts it on the home dashboard. Before it is built, it needs saying what is new: steps that another system reports, a certificate that is issued rather than promised, an undo, a progress that survives, something else.
