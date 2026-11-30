# Brief: helping volunteers reach their goals

For the developer building RTV's volunteer tools. It gives the frame, the pieces to build on, and
the tasks known so far. The UI, the order and the details are yours, worked out with the volunteer
coordinators as you show them working screens.

## The aim

Volunteers come to RTV with goals of their own and the campaigns they care about: stop the war in
Sudan, stop enforced disappearances in Balochistan. The tools help them reach those goals: see
where a campaign stands, find work they can pick up, reach the right contacts, promote the right
articles, link to the cases behind it. The volunteer chooses; the tools make the choice easy and
the effort count. They never assign or direct.

One principle, in the project owner's words: "elevate the people directly on the ground, the
people directly affected, more than we elevate ourselves."

## Patterns to read first

| Read | For |
|---|---|
| [baobab README](https://github.com/Cooperation-org/baobab/blob/main/README.md), "Add something" | How a new piece joins: repo, sign-in, components, menu |
| [baobab CONTRACT.md](https://github.com/Cooperation-org/baobab/blob/main/CONTRACT.md) | The rules: sign-in (1), web components (2), links across systems (3), theme (7), domains (11), existing systems (12) |
| [baobab PRINCIPLES.md](https://github.com/Cooperation-org/baobab/blob/main/PRINCIPLES.md), [patterns/](https://github.com/Cooperation-org/baobab/tree/main/patterns) | Why; source and publish, inputs to views |
| [baobab COMPONENTS.md](https://github.com/Cooperation-org/baobab/blob/main/COMPONENTS.md) | Components that exist, to copy from |
| [UX_PRINCIPLES.md](https://github.com/Cooperation-org/workers.vc/blob/main/UX_PRINCIPLES.md) | What a person sees |
| [evolving-volkit.md](evolving-volkit.md) | VolKit's own rules and state |

## The pieces

| Need | Lives in | State |
|---|---|---|
| Campaign work, open tasks | RTV's Taiga, `tasks.raisethevoices.org` (VM 513). Front: the Marten fork; current code is [Chiku](https://github.com/Cooperation-org/chiku). A campaign can be an epic. | Story link `<tasks-app>/p/<project>/board?story=<ref>`; keep the shape. No web component. |
| Key contacts per campaign | Odoo CRM through [Elm](https://github.com/Cooperation-org/elm); a campaign is an Odoo `utm.campaign`, shown at `/c/<id>` | RTV has no Odoo database. Elm's hostname rule for `crm-<slug>.workers.vc` is hard-coded in `src/lib/server/odoo.ts`. No web component. |
| Cases | `cases.raisethevoices.org`, [testimonies-world](https://github.com/Raise-the-Voices/testimonies-world) | Link a person: `/persons/<id>`. Counts: `/api/persons/statistics/`. Records never on a card. Google sign-in only. Has its own `contacts` (lawyers, advocates). |
| Articles | Ghost, `raisethevoices.org` | VolKit already shows team and own articles. |
| Goals, principles | HQ, a baobab backend: [design](https://github.com/Whats-Cookin/projects/blob/main/Internal/11-25-2026-hq-design.md) | Models written, not on GitHub yet; no API or components. |
| Who is in RTV, their role | VolKit membership table, free-text role | Waiting on the project owner's OK |
| Look and feel, nav, cards | VolKit `theme.css`, nav rows in the admin, `dashboards/home.json` | Yours |

## Overall plan

1. **Use what exists now.** VolKit restyled, nav to the cases app, tasks and the onboarding
   guide; campaigns set up as they actually run, in Taiga.
2. **Cards from the apps that own the data.** Each app ships its own component; VolKit arranges them.
3. **Campaigns across apps.** One campaign seen through its tasks, contacts, articles and cases,
   each linked by URL to where it lives.
4. **Goals and principles from HQ** once it has an API.

## Known tasks

| Task | Where | Note |
|---|---|---|
| Restyle VolKit | volkit | Taiga `voluntask` #1, #7 |
| Nav rows: cases, tasks, onboarding guide | VolKit admin | No code |
| LinkedTrust sign-in next to Google | testimonies-world | CONTRACT section 12 step 1 |
| Cases counts card (`static/embed/cases.js`), replacing the link-only card | testimonies-world, volkit `home.json` | Counts only |
| Tasks card (a campaign's open tasks) | Chiku/Marten fork or a layer over Taiga, on `raisethevoices.org` | Taiga's LinkedTrust sign-in: `taiga-contrib-linkedtrust-auth` |
| Move Elm's hostname rule into env | elm | Elm README, "Note for reuse". Elm also serves LinkedTrust and workers.vc |
| Campaign contacts card | elm | After RTV has a CRM |
| Decide which contacts live in the cases app and which in the CRM | team | |
| Project owner decisions: where RTV's Odoo runs; VolKit membership table | | |
| DNS record `vols.raisethevoices.org`; VolKit's LinkedTrust OIDC client | infrastructure | Missing |

## How to proceed

- Work on RTV's actual campaigns, tasks and contacts, not sample data. Show coordinators working
  screens; their feedback goes on the `voluntask` board.
- New data gets its own app or goes in the app that owns it, never copied into VolKit. Ask the
  project owner before a new repo, database or service.
- Dev VM (VM 200): run on a free port 8000-8099 (`/opt/shared/cobox/vm200-ports.md`). RTV server
  (VM 513): VolKit deploys with `deploy/ansible/`; Taiga, Marten and Ghost stay untouched.
- Elm and Chiku serve other teams too: a change there keeps them working.
- Small commits to main, pushed.
