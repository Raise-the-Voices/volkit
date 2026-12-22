# Evolving VolKit

VolKit is the volunteer dashboard for Raise the Voices: where a volunteer lands and sees what is
next for them. It arranges cards from other apps and holds none of their data. Rules come from
[baobab CONTRACT.md](https://github.com/Cooperation-org/baobab/blob/main/CONTRACT.md); section
numbers below are its sections.

## Patterns that hold long term

| What | Where it goes | Contract |
|---|---|---|
| A new feature with its own data | Its own repo: the baobab backend template, or an existing system that meets section 12. Not inside VolKit. VolKit's tables are `dashboard/models.py` only; another needs the project owner's OK. | 1, 12 |
| A card from that feature | The feature ships `static/embed/<slug>.js`; VolKit adds it as an App row and names it in `dashboards/home.json` | 2, 5 |
| Where a feature runs | Any server, on a name under `raisethevoices.org`, with `https://dash.raisethevoices.org` in its `EMBED_ORIGINS`. Browsers send sign-in cookies only within one registrable domain. | 11 |
| Sign-in | LinkedTrust (OIDC), in every piece | 1 |
| Look and feel | `dashboard/static/embed/theme.css`, `--theme-*` variables. Components take their styling from the page: no shadow DOM. | 2, 7 |
| Nav bar | `NavPlace` rows in the admin. Any URL, including the cases app. No code. | 6 |
| A record in another system | Linked by its URL in the system that owns it | 3 |
| Sensitive records (cases) | Never on a card. A card may show counts; the records stay on the cases app's own pages. | 2 |
| Template updates | `copier update` from baobab | |
| Goals, principles, patterns | HQ, a baobab backend: [HQ design](https://github.com/Whats-Cookin/projects/blob/main/Internal/11-25-2026-hq-design.md). Works without AI; anything AI proposes waits until a person accepts it. HQ is not built yet. | |
| Tasks | RTV's Taiga, `tasks.raisethevoices.org`. A goal links to its story or epic. The "Do this next" card reads Taiga's tasks and shows them, read-only. | 3, 12 |

Not used: workers.vc, GovKit, proxies.

## Ready now, no dependency on HQ

1. **Run it.** README, "Run it".
2. **Look and feel.** `theme.css`: the RTV volunteer dashboard mock's palette and type,
   [the mock](https://demos.linkedtrust.us/i/rtv-volunteer-dash/) (Taiga `#1`). Newsreader for
   the headings, Inter for the text, a purple accent, a hairline between things, a soft shadow
   under a card, dark mode with the reader's system. The mock's panels are VolKit's card slots,
   in the same order.
3. **Nav.** `deploy/seed.json`: the cases app, tasks, and the onboarding guide. Rows that
   exist are never changed.
4. **Cases card.** In the cases app: LinkedTrust sign-in next to Google (section 12 step 1: copy
   `template/backend/api/auth.py` and its `Identity` model), then `static/embed/cases.js` showing
   counts from the existing `/api/persons/statistics/` (cases repo, `backend/cases/views.py`, `def statistics`), `dash.raisethevoices.org` in `EMBED_ORIGINS`. It replaces the
   link-only card `dashboard/templates/dashboard/cards/cases.html`.
5. **Getting started card.** VolKit's own onboarding list, `dashboard/onboarding.json`: the
   guide's steps, each a link into the guide at help.raisethevoices.org. The person's ticks
   are one row each (`OnboardingState`); the counts and the certificate's state follow from
   them. The guide keeps its own checkboxes in the browser, and the team issues the
   certificate after the volunteer says they are done in the volunteer Slack
   (`finish/certificate.md`): the card says so, it does not promise an automatic issue.
   A step that another system can report moves to that system's card when it has one.

## Waiting on others

| What | State |
|---|---|
| DNS record `dash.raisethevoices.org` | Missing (NXDOMAIN, 2026-11-29); the app answers on VM 513 |
| VolKit's LinkedTrust OIDC client | Not registered |
| HQ (`hq.js`: `<hq-statements>`, `<hq-goals>`, `<hq-principles>`) | Models written (Org, Statement, Principle, Goal, Measure, Reading, Link), not on GitHub; no API, components, database or service yet |
| Tasks card from Taiga | Neither Taiga nor the Marten fork ships a component. What VolKit does have is a read of Taiga's own task API: the "Do this next" card shows the board's tasks under "From the task board", read-only, each row linking to the board. A Taiga-side component would replace the read. |
