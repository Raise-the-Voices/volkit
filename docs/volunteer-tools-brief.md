# Brief: tools that tell a volunteer what to do

For the developer building RTV's volunteer tools. This sets the frame and the pieces to build on;
the UI and the order are yours to work out with the volunteer coordinators, showing them working
screens as you go. How VolKit grows, and the rules: [evolving-volkit.md](evolving-volkit.md).

## The goal

A volunteer opens VolKit after a meeting and knows what to do next: which campaign, which
task, which contact, which article to push. Coordinators see the same thing from their side.

Campaigns are the spine. Examples: stop the war in Sudan; stop enforced disappearances in
Balochistan. Each campaign gathers its tasks, its key contacts, its articles and the cases it
concerns.

## What to build on

| Need | Lives in | Today |
|---|---|---|
| Tasks, suggested next tasks | RTV's Taiga, `tasks.raisethevoices.org` (VM 513) | Front is the Marten fork. Chiku is its current name and code: [Cooperation-org/chiku](https://github.com/Cooperation-org/chiku). A story's link is `<tasks-app>/p/<project>/board?story=<ref>`; keep that shape. A campaign can be a Taiga epic. |
| Key contacts per campaign | Odoo CRM, worked through Elm: [Cooperation-org/elm](https://github.com/Cooperation-org/elm). A campaign is an Odoo `utm.campaign`; Elm shows it at `/c/<id>`. | RTV has no Odoo database yet. Elm picks the database from the hostname; the `crm-<slug>.workers.vc` pattern is a literal in `src/lib/server/odoo.ts` and needs moving into env before an RTV hostname works (Elm README, "Note for reuse"). Where RTV's Odoo runs is the project owner's decision. |
| Cases | `cases.raisethevoices.org`, repo testimonies-world | Link to a person by URL: `https://cases.raisethevoices.org/persons/<id>`. Counts from `/api/persons/statistics/`. Case records never appear on a VolKit card, only counts and links. The cases app also has its own `contacts` (lawyers, advocates); decide with the team which contacts belong there and which in the CRM. |
| Articles to promote | Ghost, `raisethevoices.org` | VolKit already shows team and own articles (`dashboard/static/embed/volkit.js`). Promoting one is a task that links the post URL. |
| Goals, principles | HQ, a baobab backend, not built yet: [HQ design](https://github.com/Whats-Cookin/projects/blob/main/Internal/11-25-2026-hq-design.md) | One RTV principle, in the project owner's words: "elevate the people directly on the ground, the people directly affected, more than we elevate ourselves." |
| Who is in RTV, their role | VolKit, a membership table with a free-text role | Proposed, waiting on the project owner's OK |
| Look and feel | VolKit `dashboard/static/embed/theme.css`, nav rows in the admin, cards in `dashboards/home.json` | Yours to change |

## How pieces join VolKit

- A card is a web component the owning app ships (`static/embed/<slug>.js`), added under Apps in
  VolKit. Elm and Chiku ship none yet; adding one in their repo is the way, not code in VolKit.
- Every app VolKit shows cards from answers on a name under `raisethevoices.org` and signs in with
  LinkedTrust (baobab CONTRACT.md sections 1, 11).
- Anything else is a link by URL to the record in the app that owns it.
- No copies of another app's data in VolKit, no proxies, nothing on workers.vc or GovKit.

## Where to work

- **Dev VM (VM 200):** run VolKit with `manage.py runserver` on a free port 8000-8099
  (`/opt/shared/cobox/vm200-ports.md`). Elm and Chiku run the same way from their checkouts.
- **RTV server (VM 513):** VolKit, Taiga, Marten and Ghost run there. Deploy VolKit with
  `deploy/ansible/` ([deploy/INSTALL.md](../deploy/INSTALL.md)). Leave Taiga, Marten and Ghost
  running untouched.
- Small commits to main, pushed. Elm and Chiku also serve LinkedTrust and workers.vc: a change
  there has to keep those working.

## Showing progress

Coordinators see working screens on RTV's actual campaigns, tasks and contacts, not mockups.
Their feedback goes on the RTV Taiga board (`voluntask`).
