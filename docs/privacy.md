# Privacy: what VolKit keeps about people

What this app stores about a person, why, for how long and who sees it; what leaves it; and what the project
owner still has to decide. It is read from the code, so a change to what is stored changes this page in the same
commit. A person sees and downloads their own part on "Your data" (`/me/data/`, see [cards.md](cards.md)).

Who is who here:

- **volunteer**: anyone signed in.
- **editor**: staff of this app (`is_staff`).
- **superuser**: an editor who may also open every table of the admin and delete accounts.
- Whoever runs the server can read its database, its logs and its backups.

"With the account" means: until a superuser deletes the account, on the person's request
(`/people/deletions/`) or in the admin. Nothing personal expires by age unless the table says so.

## What is stored, and why

| What | Why | How long | Who sees it |
|---|---|---|---|
| Name (`User.first_name`, `last_name`) | What the person is called. Taken from LinkedTrust once, when the account has none | With the account | The person; other volunteers, on a task or board item for one person that they took or finished; editors |
| Email (`User.email`) | Links the sign-in to the account; finds the person's team, their Ghost articles and their CRM user; the team writes to it | With the account; a new address verified at LinkedTrust replaces it at the next sign-in | The person; editors; never another volunteer |
| Username (`User.username`) | Django needs one; it is made from the email | With the account; changes with the email, unless the account has a password for the admin | The person, in the download; editors whose admin rights open the table |
| Day the account was made, last sign-in | The volunteer numbers and the follow-up lists | With the account; the last sign-in replaces the one before | The person; editors |
| Editor or superuser (`User.is_staff`, `is_superuser`), groups, a password for the admin (hashed, and only if one was set) | Access | With the account | Superusers |
| `Identity`: the person's ID at LinkedTrust, and whether a setting made them an editor | Finds the account at sign-in | With the account | The person (the ID); superusers. The ID is public in a certificate published on LinkedTrust |
| `VolunteerMilestone`: first sign-in, first task taken | The volunteer numbers, the people to welcome and to follow up | With the account, also when the task was let go | The person; editors |
| `OnboardingState`: the getting-started steps and when each was ticked, when they saw the tour, when they last opened the bell, when the person asked to see all the cards (`all_cards_at`) | To show the right step, not to open the tour twice, to count what is new, to end the short home page of the first days | With the account | The person; superusers |
| `DashLayout`: how the person arranged a dashboard | Their arrangement | With the account, or until they reset it | The person; superusers |
| `TaskClaim`: a task taken, when, finished when, for how many points | Who does what, points, certificates | Unfinished: until it is let go, or runs out after the days the points rule in the admin says (5 by default). Finished: with the account | The person; other volunteers, the name, on a task for one person; editors |
| `BoardClaim`: the same for a task board item, with its title | The same | The same. An unfinished one stays while the board cannot say what became of the item | The same |
| `CertificateRequest`: which certificate and level, when asked, issued or turned down, the reason, the link, the public claim's number, and which editor decided | Certificates | With the account. The editor's name goes when the editor's account does | The person; editors |
| `PostShare`: a post the person shared | "You shared this", their activity | With the account | The person; superusers |
| `CompanyAskDraft`: the person's own words for a company ask | So they can go on writing | Until they go back to the suggested words, or with the account | The person. The admin says that a draft exists, never what it says |
| `CompanyAskShare`: an ask the person put to a company | Their activity | With the account | The person; superusers |
| `DeletionRequest`: the request to delete the account, and whether to withdraw public certificates | So a superuser carries it out | Until cancelled, or with the account | The person; superusers |
| Session: the account, whether the email is verified, where to go after sign-in, whether somebody just signed out | Signing in | It ends at sign-out or 3 days after the sign-in; ended rows are removed when the app is deployed | Nobody |
| The admin's history: who changed what record, and when | To know what was done | No limit. A deleted person's address is taken out of it | Superusers; an editor sees their own |

People who are not users can be named in what editors write: an event's speaker, a post's author and handle, a
task's text. A post to share has a public page. Deleting an account does not touch these: an editor changes them by hand.

Not stored: IP address, kind of browser, phone, home address, date of birth, who came to an event.

## What leaves this app

| To | What | When | How it is taken back |
|---|---|---|---|
| LinkedTrust, sign-in | The browser goes there and comes back with the name, the email and the ID | At each sign-in | By the person, at LinkedTrust |
| LinkedTrust, a certificate. **Public** | The person's LinkedTrust ID, the certificate or level, the date and this organization's name. No name, no email | When staff issue a certificate with no link of their own, where publishing is set up | With the account's deletion, if the person ticked that box |
| Task board | The email, to find the person's team | When the team card or the nav bar is read, only for a verified email | Nothing is kept there by this |
| Task board | The email, the role, and a name if an editor typed one | When an editor adds the person | By hand, on the board |
| CRM | The email and a name made from it: the person becomes a user there | When an editor adds the person, where the CRM is set up | By hand, in the CRM |
| Ghost | The email, to find their articles | When "Your articles" is read, only for a verified email | Nothing is kept there by this |
| X, Bluesky, WhatsApp | The words the person chose | Only when they press the button | By the person, there |

`/people/deletions/` lists the places where a superuser cleans up by hand.

## In the browser

| What | Kind | How long |
|---|---|---|
| `volkit_session` | Cookie that page scripts cannot read | 3 days, or until sign-out |
| `volkit_csrftoken` | Cookie against forged requests; it says nothing about the person | 1 year |
| `volkit-theme` | Local storage: light or dark | Until the browser's data is cleared |
| `volkit-tour-later` | Session storage: the tour was put off | Until the tab is closed |

There is no analytics, no tracking, and no font from another company. The web components of the apps listed under
Apps in the admin run on the page, so that list is a list of who is trusted.

A page the browser kept is shown again by Back only to the person it was drawn for. Signing out here does not
sign out of LinkedTrust, and the page after Sign out says so.

## Logs, cache and backups

- **The app's log** (the server's journal) takes out every email address. Account numbers can be in it, and a name
  can be in the text of an error. How long it is kept is the server's setting.
- **The web server's log** holds the IP address, the page and the time, for as long as the server's own setting says.
- **The cache** holds a person's team for 5 minutes, found by their email, and the board's tasks for
  a minute, and the text of each for an hour at most.
- **Backups** are copies of the whole database, on the same server: one each night, the last 14 kept, and one before
  each database change, the last 10 kept. The second kind goes by number and not by age, so a deleted person can stay
  in one until ten newer copies are made.

## Decisions the project owner has to take

Some volunteers may be at risk, and these are not the code's to decide. Each has a recommended answer.

1. **Who may come in.** Whether a first sign-in is enough to be a volunteer here. Recommended: the team lets each new
   person in (see [proposals.md](proposals.md), 8).
2. **Public certificates.** Issuing one can publish it under the person's LinkedTrust ID, and it is withdrawn only
   when the account is deleted. Recommended: publish only for a person who said yes when they asked for it, and let
   them withdraw one and keep the account.
3. **Names.** The name comes from LinkedTrust and the person cannot change it here. Recommended: a name field on
   "Your data" where a person may use an alias, and that is what other volunteers see.
4. **The task board.** What the board itself says, and to whom, is set on the board. Recommended: go through its projects
   and settings, and make a project public only when everyone named in it agreed.
5. **The CRM.** Adding a person makes them a CRM user. Recommended: do it only for those whose work needs it, with the
   least access that does it.
6. **How long people are kept.** No account expires. Recommended: delete an account nobody ever signed in to after 90
   days, and write to a person who has not signed in for 24 months before deleting theirs.
7. **How fast a deletion is done.** A request waits for a superuser and nobody is told by email. Recommended: 30 days at
   the most, with two named people who look at the list, and the promise written on "Your data".
8. **Backups.** Recommended: encrypt them, keep one copy off the server, delete every copy after 30 days, the ones made
   before a database change included, and name the two people who may open them.
9. **Server logs.** Recommended: keep the web server's and the app's logs for 14 days.
10. **A privacy page for volunteers.** The footer and "Your data" link to one when `VOLKIT_PRIVACY_URL` is set.
    Recommended: publish a short one, made from the sections above, before inviting more people.
11. **A lost phone.** A person can sign out only in the browser they are using. Recommended: add "Sign out everywhere"
    to "Your data".
