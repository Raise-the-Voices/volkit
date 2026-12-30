# When something is wrong

For the person on duty. Commands run on the app server. `<volkit_host>` is the site's name, as in `/opt/volkit/vars.yml`.
The server is set up from [deploy/INSTALL.md](../../deploy/INSTALL.md).

Do not delete anything to make a problem go away. Write down the time and what you saw.

## The first five minutes

**1. Is it down?** Open the site in a private window, on a phone network if you can.

| You see | Start with |
|---|---|
| "Back in a moment" | the app: step 2 |
| "Something went wrong" | the app or its database: step 2 |
| A certificate warning | [the certificate](#a-certificate-warning) |
| Nothing at all, the browser cannot connect | the server, the host machine or DNS: [a lost server](#the-server-is-lost) |
| The page, with one card saying it cannot be loaded | [one card](#one-card-cannot-be-loaded): nothing to restart |

**2. Look.**

```
systemctl status volkit
sudo journalctl -u volkit -n 100
sudo nginx -t && systemctl status nginx
df -h /                                   # a full disk
sudo -u volkit git -C /opt/volkit/app log -1 --oneline    # the version on disk
curl -s -o /dev/null -w '%{http_code}\n' -H 'Host: <volkit_host>' http://127.0.0.1/api/nav/
```

The last line prints `200` when nginx and the app answer. If it does and visitors still cannot open the site, the fault
is in front of this server: DNS, or the server that holds the certificate.

**3. Restart, once.**

```
sudo systemctl restart volkit
```

If it is still down, find your symptom below. **Did it start after a deploy?** See [going back](#it-broke-after-a-deploy).

## By symptom

### "Back in a moment" stays
nginx runs and the app does not answer. `sudo journalctl -u volkit -n 100` says why. A settings error names the setting:
correct it in `/opt/volkit/vars.yml`, then [apply it](#apply-a-change-in-varsyml).

### "Something went wrong" on every page
Read the journal. `OperationalError` means the database cannot be reached: ask whoever runs the database server. If the
error names Redis and `volkit_redis_url` is set: `redis-cli ping` should say `PONG`. `sudo systemctl restart redis-server`;
if that does not help, empty `volkit_redis_url` and apply.

### The whole site is very slow
Often a source the pages read is slow, most of all the task board. Restarting helps only for a moment. If the board is the
cause, empty `volkit_task_board_url` and apply: the board is no longer read and its cards say they are not set up.
Put it back afterwards.

### Nobody can sign in
Check that LinkedTrust itself is up. In the journal, look for errors at `/auth/linkedtrust/callback`. A changed client
secret or a changed host name both stop sign-in. A superuser can still sign in at `/admin/`.

### One card cannot be loaded
The system it reads is down or refuses: Ghost, the task board or the cases app. The rest of the site works. Tell whoever
runs that system.

### It broke after a deploy
Follow [Going back](../../deploy/INSTALL.md#going-back). Read it to the end before the first command: what was written
after the copy is lost. Then revert the change on `main`, or switch the Deploy workflow off, so the next merge does not
bring it back.

### A deploy failed
The log in GitHub Actions says which step stopped. If it stopped at nginx, the new version is running behind the old
nginx settings. Otherwise the code was put back, and **the database may already be changed.** If the site works, fix the
cause and deploy again. If it does not, [go back](#it-broke-after-a-deploy).

### A certificate warning
This server's nginx listens on port 80 only. The certificate is held and renewed by the server in front, on the host
machine, and nothing about it is in this repository. How to check and renew it: the owner writes it in the team's private place.

### "No backup since ..." on the home page
```
journalctl -u volkit-backup -n 50
sudo systemctl start volkit-backup
df -h /
```
A new copy removes the oldest of the fourteen nightly ones.

### The alarm email from GitHub
The `Watch` run could not open the front page three times. Start at [the first five minutes](#the-first-five-minutes).

## Apply a change in vars.yml

```
sudo nano /opt/volkit/vars.yml
sudo -u volkit git -C /opt/volkit/app rev-parse HEAD       # the version on disk
sudo /usr/local/sbin/update-volkit <that sha>
```

With no commit given, the script deploys the newest `main`. It needs GitHub to be reachable.

## The server is lost

The repository holds the code and the way to deploy it. It does **not** hold:

| What | Is there a copy off the server? |
|---|---|
| `/opt/volkit/vars.yml` (every setting and secret) | the owner writes it in the team's private place |
| The database copies in `/opt/volkit/backups/` (on this server only) | the owner writes it in the team's private place |
| The `deployer` user's key line and `sudo` rule | the owner writes it in the team's private place |
| The DNS record and the certificate server's settings | the owner writes it in the team's private place |

The database itself is on another machine. If it survived, no restore is needed.

1. Make a new server, and follow [INSTALL.md](../../deploy/INSTALL.md) from the top with the saved `vars.yml`.
   Without it, every secret is made or asked for again (see below).
2. If the database is lost too, make it again, then load the newest saved copy as in
   [Going back](../../deploy/INSTALL.md#going-back). With no copy saved off the old server, the data is gone.
3. Point DNS and the certificate server at the new machine.
4. Set the `RTV_SSH_*` secrets in GitHub to the new server.
5. Sign in, and check that a volunteer's page shows their tasks and points.

## A secret has leaked

Change it where it was made first, so the old value stops working. Then put the new one in `vars.yml` and
[apply it](#apply-a-change-in-varsyml). Removing it from a chat or from git history is not enough.

| In `vars.yml` | What it opens | Change it at |
|---|---|---|
| `volkit_secret_key` | signs the sessions | here: `python3 -c 'import secrets; print(secrets.token_urlsafe(50))'`. Everyone signs in again |
| `volkit_database_url`, `volkit_database_url_owner` | all the data | the database server. The site fails until applied |
| `volkit_oidc_client_secret` | the sign-in client | LinkedTrust |
| `volkit_ghost_content_key`, `volkit_ghost_admin_key` | the site's posts; the admin key can also write | Ghost admin, Integrations |
| `volkit_crm_key` | adding users to the CRM | the CRM |
| `volkit_task_board_auth` | project admin on the task board | the task board |
| `volkit_task_board_token` | adding people to a team | here and on the task board (`TAIGA_TEAM_WRITE_TOKEN`), the same value |
| `volkit_linkedtrust_client_secret` | publishing and withdrawing public claims | LinkedTrust |

**The deploy key** (`RTV_SSH_KEY` in GitHub): first remove its public half from the `deployer` user's `authorized_keys` on
the server, then make a new pair. Changing only the GitHub secret leaves the old key working.

**A person's account was taken over:** in `/admin/`, open the user and untick **Active**. If their email is in
`volkit_admin_emails`, take it out and apply.

**Personal data got out** (a database copy, the server): people here may be at risk. Who decides what to tell them, and
who is told first: the owner writes it in the team's private place.

## Who has access

At least two people for each. One person alone is a risk. This repository is public, so copy this table to the team's
private place and fill it in there. **Never write the names here.**

| Access | First person | Second person |
|---|---|---|
| SSH and `sudo` on the app server | | |
| The host machine (server console, certificate) | | |
| DNS and the domain registrar | | |
| The database server | | |
| GitHub: repository admin and Actions secrets | | |
| LinkedTrust: the sign-in client | | |
| Ghost admin | | |
| Task board admin | | |
| CRM admin | | |
| VolKit superuser | | |
| The saved copy of `vars.yml` | | |
