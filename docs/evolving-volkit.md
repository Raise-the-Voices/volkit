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
| Tasks | RTV's Taiga, `tasks.raisethevoices.org`. A goal links to its story or epic. The "Do this next" card reads Taiga's tasks; a volunteer's claim on one is kept in VolKit (`BoardClaim`), and nothing is written to Taiga. | 3, 12 |

Not used: workers.vc, GovKit, proxies.

## Built, no dependency on HQ

1. **Run it.** README, "Run it".
2. **Look and feel.** `theme.css`: a white page, a deep purple bar, a purple accent, a hairline round a
   card, Commissioner for all the text ([docs/design-system.md](design-system.md)), over the shapes of
   [the mock](https://demos.linkedtrust.us/i/rtv-volunteer-dash/) (Taiga `#1`), light by default and dark when the person
   chooses it. The mock's panels are VolKit's card slots,
   in the same order.
3. **Nav.** `deploy/seed.json`: the cases app, tasks, and the onboarding guide. Rows that
   exist are never changed.
4. **Cases card.** VolKit's own `<volkit-cases>` (`dashboard/static/cases.js`) shows the rows its
   backend reads from the cases app, masked there: [cards.md](cards.md), "Cases that need a voice".
   "Cases you follow" is the cases app's own component, `embed/my-cases.js`.
5. **Getting started card.** VolKit's own onboarding list, `dashboard/onboarding.json`: the
   guide's steps, each a link into the guide at help.raisethevoices.org. The person's ticks
   are one row each (`OnboardingState`); the counts and the certificate's state follow from
   them. The guide keeps its own checkboxes in the browser. Finishing is a mark of the person's
   own progress: nothing is issued for it, and the card promises no certificate.
   A step that another system can report moves to that system's card when it has one.

## Waiting on others

| What | State |
|---|---|
| HQ (`hq.js`: `<hq-statements>`, `<hq-goals>`, `<hq-principles>`) | Models written (Org, Statement, Principle, Goal, Measure, Reading, Link), not on GitHub; no API, components, database or service yet |
| Tasks card from Taiga | Neither Taiga nor the Marten fork ships a component. What VolKit does have is a read of Taiga's own task API: the "Do this next" card shows the board's tasks under "From the task board", each row linking to the board, and lets a volunteer claim one. A Taiga-side component would replace the read. |

The site is live at `https://dash.raisethevoices.org`, and its LinkedTrust client is registered.

## Next, each needs the project owner's OK

| What | State |
|---|---|
| Events filled from Google Calendar and Mobilize | Not built; an editor types each event |
| My impact | Not built; no source of record chosen |
| Learning | Not built |
