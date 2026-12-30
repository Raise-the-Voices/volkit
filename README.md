# VolKit

The Raise the Voices volunteer dashboard. One page: what is next for me.

![The dashboard](docs/images/2-dashboard.png)

*The screenshots on this page use made-up demo data.*

## Contents

- [What you can do here](#what-you-can-do-here)
- [Sign in and get started](#sign-in-and-get-started)
- [Do this next](#do-this-next)
- [Your certificates](#your-certificates)
- [Amplify](#amplify)
- [What happened](#what-happened)
- [Cases and your team](#cases-and-your-team)
- [On your phone](#on-your-phone)
- [Make the page yours](#make-the-page-yours)
- [For editors](#for-editors)
- [For developers](#for-developers)

## What you can do here

| I want to | Go to |
|---|---|
| Take a task and finish it | [Do this next](#do-this-next) |
| See what I have earned | [Your certificates](#your-certificates) |
| Share a post or write to a company in my own words | [Amplify](#amplify) |
| See what I have done | [What happened](#what-happened) |
| Find the cases that need a report | [Cases and your team](#cases-and-your-team) |

VolKit does not keep other tools' records. A task from the board, a case and an article stay where they
live, and VolKit links to them.

## Sign in and get started

Sign in with your LinkedTrust account. The first time, the page shows the getting started steps. Tick each one as you
finish it.

![The getting started steps](docs/images/1-onboarding.png)

When all four are ticked, the dashboard opens. "Take the tour" in the top right walks through each card.

In your first days the page has four cards: Getting started, Do this next, your certificates and the cases. The rest come when
you finish your first task, or 14 days after your first sign-in. **Show the other cards now**, under them, brings them now.

## Do this next

Tasks you can take. Each one says what it is, how long it takes and what it earns.

![Do this next](docs/images/4-do-this-next.png)

1. Press **Claim this task**. Others see that it is taken.
2. Do the work. A task from the board is done on the board; use the link on the row.
3. Press **I finished it** (for a board task this checks the board first). Points are added once the task is done.

"Open the task" shows the full description, the team, the time, the points and the deadline. On that page
the buttons are **I finished it** and **Let it go**.

![A task's page](docs/images/9-task-page.png)

- **From the task board** lists open work from the team's task board.
- **Added here** lists extra tasks the editors add.
- A late task is marked "Overdue". It stays on the list.
- You can let a task go until you have finished it.

## Your certificates

What you have earned and what is next.

![Your certificates](docs/images/5-certificates.png)

- **Volunteer, Raise the Voices** is complete when you tick all the getting started steps. It is a mark of your own progress: nothing is issued for it.
- **Case Advocate** is earned with points from finished tasks. It has three levels: Silver, Gold and Platinum.
- At a level, press **Request certificate**. The team checks your tasks and issues it. The card then links to it.

## Amplify

### Posts you can share

You get the link and the facts. The words are yours; nothing here is written for you to post.

![Posts you can share](docs/images/6-posts.png)

Press **Share…**, **Bluesky**, **X**, **WhatsApp** or **Copy link**. Each post has a public page with the facts and a
link preview. The card says "Shared" beside posts you have shared.

### Ask a company to help

![Ask a company to help](docs/images/7-ask.png)

Each ask names a company, the facts and a quote to start from. Press **Edit the draft** to write it in your own
words. Only you see your draft. **Post to Bluesky** and **Post to X** use your words if you wrote any, and the
starting quote if you did not.

## What happened

![Your activity](docs/images/8-activity.png)

**News** shows new posts from the Raise the Voices site. **Your activity** shows what you did: tasks you took,
posts you shared, steps you ticked. The full list is at `/d/activity/`.

## Cases and your team

When the cases app and the task board are connected, two more cards appear:

- **Cases that need a voice** lists cases waiting for a report, six at a time. A row shows the name as the case publishes it, where the case is and how long since the last report. The name opens the case in the cases app. **Search for news** opens the same case in a new tab, where a report is added, and **How to search and report**, under the list, opens the volunteer guide. Private case details are never shown here.
- **Your team** shows the team you are on.

## On your phone

The cards stack in one column and the menu moves behind a **Menu** button.

<img src="docs/images/10-phone.png" alt="The dashboard on a phone" width="320">

## Make the page yours

- **All cards / One at a time**: show everything, or one card.
- Drag a card to move it, and **Reset layout** to go back to the default order.
- The sun button in the top bar switches between light and dark.
- Your arrangement is saved for you. Nobody else's page changes.

## For editors

Editors are staff accounts. They see extra buttons: add a task, a post, an event; edit or delete one.

- **Certificate requests** (`/certificates/requests/`): who asked, and the tasks they finished. Press **Issue**, with a link to the certificate or, when LinkedTrust is set up, without one.
- **Finished tasks** (`/tasks/completions/`): what was done. A task that someone took is archived, not deleted.
- **Volunteer numbers** (`/people/progress/`): how many volunteers signed in, took a first task, finished one and came back after 30 days. The number to watch is on top: the share who finished a first task within 7 days. Press a number to see who they are. Under the numbers, **Needs follow-up** lists the new people to welcome within 48 hours, the people who signed in 7 days ago or more and took no task, and those who took one and have not signed in for 21 days.
- **Add people** (`/people/`): one email makes an account here, in the CRM and on the task board, then shows a message to copy to the new person. No email is sent.

For the team, off the screen: [welcoming a new volunteer](docs/team/welcome.md) and [watching five volunteers use the
site](docs/team/volunteer-interviews.md).

## For developers

You need [uv](https://docs.astral.sh/uv/), Python 3.10 or newer (CI runs 3.12), and Node 22 for the
tests: some of them run the pages' scripts.

```
uv venv && uv pip install -r requirements.txt
cp .env.example .env          # then set DATABASE_URL, below
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py runserver 8099
.venv/bin/pytest
```

- `DATABASE_URL` in `.env`: for a first look, `sqlite:///volkit-dev.sqlite3` needs nothing else. For Postgres, as on
  the server, make the database and its user first and give their address.
- Without a LinkedTrust client, leave the two `OIDC_` lines empty, sign in at `/admin/` as the superuser, then open `/`.
  To get a client, see [Sign-in](docs/reference.md#sign-in-linkedtrust).

Before a pull request:

```
uv pip install -r requirements-dev.txt
.venv/bin/pytest
.venv/bin/ruff check .
node --test tests/*.test.mjs
```

Two sets of tests are left out of a plain `pytest` and need Postgres in `DATABASE_URL`: `pytest -m concurrency`
(with `pg_dump` and `psql`), and `pytest -m browser` (after `.venv/bin/playwright install chromium`).

- [docs/reference.md](docs/reference.md): cards, settings, sign-in, publishing on LinkedTrust, links
- [docs/design-system.md](docs/design-system.md): the theme and type scale
- [docs/evolving-volkit.md](docs/evolving-volkit.md): how VolKit grows
- [docs/privacy.md](docs/privacy.md): what is kept about people, for how long, who sees it
- [docs/team/emergency.md](docs/team/emergency.md): what to do when something is wrong, and who has access
- [docs/proposals.md](docs/proposals.md): what needs the project owner's OK
- [CLAUDE.md](CLAUDE.md) and [AGENTS.md](AGENTS.md): working rules
