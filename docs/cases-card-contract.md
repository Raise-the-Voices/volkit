# The "Cases that need a voice" card: the contract, and the four things it waits for

**Status, 2026-12-27.** Written 2026-12-06 for Golda's sign-off, before the card was built. The card is
live, and how it works now is in [cards.md](cards.md), "Cases that need a voice". Where the two
differ, cards.md is right:

- VolKit draws the card with its own `<volkit-cases>`, from its own backend's `/api/cases/`. It does
  not mount the cases app's `<cases-watchdog>`, which is published at `embed/cases.js`.
- The rows are masked by the cases app, not counts only.
- "Your team" reads its members from the task board (blocker 4).

"The second element, `<rtv-my-cases>`" and its markup contract are in use as written. The blockers and
the order at the end are kept as the record of what was asked.

Every endpoint, field name and setting below was read in the source of the two apps:

- the cases app: `/home/aya/testimonies-world/backend` (`cases/views.py`, `cases/serializers.py`,
  `cases/card/serializers.py`, `cases/permissions.py`, `testimonies/settings.py`) and its frontend
  (`frontend/src/routes/`);
- VolKit: `/home/aya/volkit` (`dashboard/cards.py`, `dashboard/templatetags/dashboard_tags.py`,
  `CLAUDE.md`).

The live app was not called for this document.

## What the mock shows

`https://demos.linkedtrust.us/i/rtv-volunteer-dash/`, the card "Cases that need a voice" —
"from the cases database, and who works them with you":

| Row | Name | Status | Location | Last report | Action |
|---|---|---|---|---|---|
| 1 | Khalid M. | detained | Port Sudan | 94 days since last report | search for news |
| 2 | Leyla A. | disappeared | Khartoum | 41 days since last report | share her case |
| 3 | Yousif T. | detained | El Fasher | 33 days since last report | draft a question |

Beside it, "Your team" — "Sudan": four people with their role (team lead, research, social media,
research) and the line "Team call Thursday 6pm UTC".

## What a VolKit card may hold

VolKit's rule (`CLAUDE.md`): "No sensitive record in a component: the cases app keeps the records,
VolKit shows counts." A card of the dashboard never carries a case record, and a card with nothing
to show hides.

So the card has two parts, and they are not the same part:

- **counts** — how many cases need attention, how many are stale. A count is not a record.
- **links** — to the case's own page in the cases app, `https://cases.raisethevoices.org/persons/<id>`,
  where the record is.

The rows in the mock are the cases app's business: they are what the cases app already publishes
in its card projection (`/api/persons/<id>/card/`, `cases/card/serializers.py`): the name at the
level the case publishes it (a blank level publishes the full name; "partial" gives "Ahmed
Al-Hassan" → "Ahmed A."; "anonymous" withholds it), the location at the level the case allows
(`public_location_level`: country / district / city / withheld), the status, and what was withheld
(`withheld`). The mock's "Khalid M." is a name at the partial level; "Port Sudan" is a disclosed location.

## The contract

**Who ships the component: the cases app.** A web component talks only to its own backend, given
as `data-up`, and a VolKit component has no business calling the cases app's API. So the cases app
publishes one file:

```
https://cases.raisethevoices.org/embed/cases.js
```

**The element:** `<cases-watchdog>` — one element, one job: the cases that need a voice.

**The attributes** come from the App row VolKit holds in its admin (slug `cases`):

| Attribute | Value | Why |
|---|---|---|
| `data-up` | `https://cases.raisethevoices.org` | the app's API — the component's own backend |
| `data-app` | `https://cases.raisethevoices.org` | the app's page — the component builds links from it |

No hostname is written in the file. The component reads both from the attributes.

**What it calls:** `GET <data-up>/api/persons/attention/` with `credentials: 'include'`, so the
viewer sees what the cases app lets that viewer see, and nothing else. The endpoint is on the
cases app's main (its PR 202). The response is `{"count": N, "entries": [...]}`. `entries` holds
every open, published case, or the first `?limit=N` of them. `?limit` has no default and no
maximum, and a missing, unreadable or non-positive value means no limit. `count` is every case that
qualifies, whatever the limit. Entries are ordered most urgent first: a case with no public report
comes first, then the case longest without one. Only public reports count, so a private report
never makes a case look fresh. One entry per case that needs a voice:

```json
{
  "id": 12,
  "display_name": "Khalid M.",
  "status": "detained",
  "status_label": "Detained",
  "location": { "country": "Sudan", "display": "Port Sudan" },
  "days_since_last_report": 94
}
```

A case that has never had a public report has `days_since_last_report: null` and `severity:
"serious"`. `location` is always present in an entry, and is `null` when the case withholds it (the card
payload leaves the key out, and the entry fills it with null). `withheld` is a list of labels that
name what was taken out and never its value: `precise location`, `identity`, `photograph`,
`other restricted information`. It is `[]` when nothing is withheld. A withheld name shows as
`Identity withheld` in `display_name`. An entry has
no URL field. The component does not build the link from a hostname in the
payload: it links to `<data-app>/persons/<id>`.

**Following:** an entry also carries who follows the case. `adopted_by_me` is true when the viewer
follows it. `adopter_name` is the follower's name, or `null`: it goes only to a signed-in Volunteer or
higher, and never on a case that withholds anything. `adoption_expires_on` is the date the follow ends
(`YYYY-MM-DD`), given only to the follower, and `null` to anyone else. `GET <data-up>/api/persons/attention/?adopted=1`
returns only the cases the viewer follows, in the same `{count, entries}` shape; a signed-out viewer
gets `{"count": 0, "entries": []}`.

```json
{
  "id": 12,
  "display_name": "Khalid M.",
  "status": "detained",
  "status_label": "Detained",
  "location": null,
  "days_since_last_report": null,
  "severity": "serious",
  "withheld": [],
  "adopted_by_me": true,
  "adopter_name": "Sam",
  "adoption_expires_on": "2026-12-30"
}
```

**Staleness:** the cases app owns the 30 and 90 day steps and says the result in each entry's
`severity` (`ok`, `warn`, `serious`; a never-reported case is `serious`). VolKit reads `severity`
and does not recompute it from the days. A row that carries no `severity`, or one VolKit does not
know, is read from its days, as the card did before.

**What it renders:** the count in the card's heading (the mock's "3 need attention"), and one row
per case: the name, at the level the case publishes it, as the link, the status, the location, and "N days since last report".
Nothing else: no id on the page, no internal field, no free text from the record, no photo.

**What it never does:** write; call anything but its own backend; show a case the cases app did not
give it; show anything when the list is empty (the card hides, the way every VolKit card hides).

**Signed out:** `<rtv-my-cases>` gets the same empty list signed out as with nothing followed, so
VolKit's `static/cases-signin.js` asks `GET <data-up>/api/activity/` and, only on the refusal
for a signed-out person, shows "Sign in to Cases to see the cases you follow" in its place. This
leans on another app's endpoint: once the component says signed out itself, delete the file. The
App row's `app_url` ends in `/testimonies/`, where the cases app's pages are.

**The second element, `<rtv-my-cases>`:** the cases app's component for "Cases you follow", in
`https://cases.raisethevoices.org/embed/my-cases.js`. Same attributes (`data-up`, `data-app`), same
rule: it talks only to the cases app. It reads `GET <data-up>/api/persons/attention/?adopted=1` with
`credentials: 'include'` and writes nothing: no buttons, no requests but that one. Each row has the
case's name as the link to `<data-app>/persons/<id>`, the status, the days since the last report
(`No report yet` when `null`) with the server's `severity`, and "Renew by <date>" from
`adoption_expires_on`; seven days or fewer to that date shows as a warning. Soonest renewal first.
It hides when there is no `data-up`, and when the request answers 401, 403 or 404, is not `ok`, or fails. It is the one card that does **not** hide on an empty list: a person who follows no cases sees a calm line and `a.my-cases-find`, an invitation to find one. That is an exception to "a card with nothing to show hides".

*Markup contract (the cases app's markup; VolKit styles these class names and never changes the markup):*

- `.my-cases-list` > `.my-cases-row` > `a.my-cases-name` (a `span` when there is no link), `span.my-cases-status` (may be absent), `span.my-cases-stale` (+ `.my-cases-ok`, `.my-cases-warn` or `.my-cases-serious`) holding `span.my-cases-dot` (+ the same severity class) and the days text, `span.my-cases-renew` (+ `.my-cases-warn` at seven days or fewer; may be absent).
- Empty: `div.my-cases-empty` (a paragraph).
- `a.my-cases-find`: in both states, may be absent.

*Styles:* in `dashboard/static/dashboard.css`, next to the `.cases-*` rules (`volkit.css` holds only the `volkit-*` cards). `rtv-my-cases[hidden]` has its own rule so the component's `host.hidden = true` is not defeated by `display: block`. The browser
calls the cases app, so the VolKit origin must be in the cases app's `CORS_ALLOWED_ORIGINS`.

**VolKit's side**, when the component exists:

- `dashboards/home.json`: the card becomes
  `{"id": "cases", "title": "Cases that need a voice", "app": "cases", "tag": "cases-watchdog",
  "requires": "VOLKIT_CASES_URL"}` — replacing today's link card
  (`dashboard/templates/dashboard/cards/cases.html`, one `<a>` to the cases app).
- The App row (admin → Apps): slug `cases`, name "Cases", app_url and api_url
  `https://cases.raisethevoices.org`, embed_url `https://cases.raisethevoices.org/embed/cases.js`.
  Its origin goes into the Content-Security-Policy (`dashboard/security.py`), which is what lets
  the browser load the file.
- The "Cases you follow" card (`id` `my-cases`, full width, under the cases and team row) is
  `{"tag": "rtv-my-cases", "app": "cases", "script": "embed/my-cases.js"}`. The App row gives
  `data-up` and `data-app`; `script` is a relative path on the app, resolved against the App's
  `app_url`. The origin is already in the script policy through `embed_url`, so the App row does not change.
- `VOLKIT_CASES_URL` stays the switch: unset means the card is off, not an error.

## The four blockers

### 1. The masked list is on the cases app's main; the component file is not

The mock's row is the card projection: the name at the level the case publishes it, disclosed
location, status, days since the last report. Today the masked projection exists for **one case at a time**
(`GET /api/persons/<id>/card/`), and the list of the cases that need a voice
(`GET /api/persons/watchdog/`) answers with `PersonListSerializer` — the advocate's own record:
the full name, the aliases, the date of birth, `rough_location`, everything except
`medical_notes` and `precise_location`. That is not what may go on a dashboard.

The cases app's main has the masked list the mock needs (`GET /api/persons/attention/`). Its
`embed/cases.js` is not on its main yet, so there is nothing for VolKit to mount from the cases
app.

### 2. Two sign-ins, and no way for VolKit's backend to ask

The cases app signs in with Google only: allauth, `SOCIALACCOUNT_PROVIDERS = {'google': ...}`
(`testimonies/settings.py`). Its API takes a session cookie and nothing else:
`DEFAULT_AUTHENTICATION_CLASSES = ['rest_framework.authentication.SessionAuthentication']` — no
token, no client credentials. VolKit signs in with LinkedTrust (`django-linkedtrust-auth`).

Consequences: a VolKit viewer's identity means nothing to the cases app, so the component can
only show what an anonymous visitor sees (published cases) or what a separately signed-in Google
user sees; VolKit's backend cannot fetch the counts itself; and for the browser to call the cases
API from the VolKit page, the VolKit host has to be in the cases app's `CORS_ALLOWED_ORIGINS`
(it already sets `CORS_ALLOW_CREDENTIALS = True`).

Decision: does the cases app take a LinkedTrust sign-in, or does the card stay with what the public
catalog shows?

### 3. The rule against a record, against the mock

VolKit's rule: no sensitive record on a VolKit card. The mock puts four fields of a case on the
dashboard. A masked projection is still a record — the cases app decides what it publishes, but
VolKit's own rule says the record stays in the cases app.

The mock's row actions ("search for news", "draft a question") are a second half of this: as
VolKit tasks, their titles would carry the case's name, and VolKit's `Task` table would then hold
a copy of another system's record. VolKit's existing task ("Search the news for a case and add a
report") says no name; the mock's say "Khalid M.".

Decision, three parts:

- does the card show counts and a link to the cases app only, or masked rows?
- if masked rows: who owns the masking, and is that VolKit's rule bent for one card?
- do the task titles keep names out?

### 4. "Your team" has no source

Nothing here holds a team. VolKit holds no list of members (and a new table about people needs the
project owner's OK). The cases app's groups are roles — Volunteer, Advocate — not teams, and its
`CaseworkRecord` says who did a piece of work, not who is on a team. Taiga holds the project
members, and VolKit never reads Taiga's API: it links to a story by URL. The team call time is in
the team chat, which no app here can read.

Decision: where does a team come from — Taiga (so the card is shipped by the tasks app), a
membership table in VolKit, or nowhere for now?

## The order, if it is approved

1. The cases app: the masked list endpoint and `embed/cases.js`, plus the CORS origin.
2. The sign-in decision (blocker 2) — if LinkedTrust is added, both apps change.
3. VolKit: the App row, the dashboard file, and the card template.
4. The "Your team" card, after its source is decided.
