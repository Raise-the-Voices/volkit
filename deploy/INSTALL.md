# Install on the RTV server

Before the first run:

- Ansible (`ansible-playbook`) is on the server. The playbook does not install it.
- The database exists, with a role that reads and writes rows and an owner role that runs the migrations.
- The sign-in client is registered, with `https://<volkit_host>/auth/linkedtrust/callback`.
- DNS and the server that holds the certificate send `volkit_host` to this server, whose nginx listens on port 80.

No value in `vars.yml` starts with `$`: in `.env` that is read as the name of another variable, and the app does not
start.

```
sudo git clone https://github.com/Raise-the-Voices/volkit /opt/volkit-src
sudo mkdir -p /opt/volkit && sudo cp /opt/volkit-src/deploy/ansible/example-vars.yml /opt/volkit/vars.yml && sudo chmod 600 /opt/volkit/vars.yml
sudo nano /opt/volkit/vars.yml
cd /opt/volkit-src && sudo ansible-playbook -i deploy/ansible/inventory.ini deploy/ansible/playbook.yml -e @/opt/volkit/vars.yml
systemctl status volkit
```

The first admin, who alone can delete accounts and open everything in `/admin/`:

```
sudo -u volkit /opt/volkit/venv/bin/python /opt/volkit/app/manage.py createsuperuser
```

## The deploy from GitHub

`deploy/update-volkit.sh` is the script the deploy runs. It is installed at
`/usr/local/sbin/update-volkit`, and the `deployer` user's key is forced to run
that and nothing else:

```
sudo install -m 0755 /opt/volkit-src/deploy/update-volkit.sh /usr/local/sbin/update-volkit
```

The playbook does not make the `deployer` user. It needs a shell login with the public half of the key, and the
right to run `/usr/local/sbin/update-volkit` with `sudo` and no password. The private half, the server's address
and its SSH port are the repository's Actions secrets `RTV_SSH_KEY`, `RTV_SSH_HOST` and `RTV_SSH_PORT`.

- The user's `authorized_keys` line and `sudo` rule, as they are on the server, are kept in the team's private place, never in this public repository.

A key that is forced to run one command gets the workflow's command, with the commit in it, only if that forced
command passes it on. In a deploy's log, the line `volkit <sha> <subject>` names what went on: it should be the
commit CI ran for.

The playbook puts the repo's copy there on every deploy, so the script on the
server and the script in the repo are the same script. A change to it is used from
the next deploy on.

A deploy that fails before the restart puts the code back to the version that is
running, and says which step stopped it. It does not put the database back.

The script deploys the commit it is given:

```
sudo /usr/local/sbin/update-volkit            # main's tip
sudo /usr/local/sbin/update-volkit <sha>      # that commit
```

The workflow passes the commit the CI run was for, so what goes on the server is
what was checked. `main`'s tip is not used: it moves while the deploy runs, and a
deploy can then ship a commit nobody tested.

After the playbook the script asks this server for the site under the name `dash.raisethevoices.org`. A server
with another name reports "volkit not answering" though the deploy worked: change the name in the script.

## Prompt for a Claude session on the server

```
CONSTRAINT: do NOT point to demo in anything. No demos.linkedtrust.us or any demo host in config, nav, links, docs or code.
CONSTRAINT: the Ansible playbook in the repo is the record of the deploy. Run it on this server; any step done by hand goes back into the playbook, pushed.

You are on the RTV server. It runs Taiga (tasks.), Marten (help.) and Ghost (raisethevoices.org). Do not change or restart them.
Goal: deploy VolKit, the RTV volunteer dashboard: https://github.com/Raise-the-Voices/volkit. Read README.md and deploy/ansible/.

Check and report first: free memory/disk; python3 --version (needs 3.10+); port 8010 free (Taiga uses 8000, 8003, 8888); ansible installed (ask before installing); git push access to GitHub (Raise-the-Voices, Cooperation-org); nginx gets its own vhost only.

Ask the project owner, one line each:
- Hostname under raisethevoices.org (DNS and Caddy are set on the Proxmox host).
- DB: ask the project owner to run on the Proxmox host: sudo ~/cobox/scripts/create-app-db.sh volkit. Never local Postgres, never SSH to the database server.
- LinkedTrust OIDC client, redirect https://<host>/auth/linkedtrust/callback.
- Ghost Content key (+ Admin key for drafts). Unset = card off, fine to ship.

Then:
1. Clone; copy example-vars.yml to /opt/volkit/vars.yml (chmod 600, never committed); fill in.
2. sudo ansible-playbook -i deploy/ansible/inventory.ini deploy/ansible/playbook.yml -e @/opt/volkit/vars.yml
3. Use it as a volunteer: sign in, click every top link and card link, check phone width. Fix in the repo, push to main.
4. Registry: clone github.com/Cooperation-org/cobox, add VolKit to the RTV server's row in app-registry.md, push.

Not yours: "To do next" (Taiga) waits on baobab; cases stays a link. Framework problems: github.com/Cooperation-org/baobab, SCRATCH.md (format at its top).
Done: a volunteer signs in at the hostname, registry pushed, URL on its own line in your last reply.
```

## When the site is down

[docs/team/emergency.md](../docs/team/emergency.md) is the runbook: the first minutes, each symptom, a lost server, a
leaked secret and who has access.

`.github/workflows/watch.yml` opens the front page every 15 minutes, and a run that fails is an email
from GitHub to the person who last changed its schedule. On the server:

```
systemctl status volkit                      # is the app running
sudo journalctl -u volkit -n 50              # what it said last
sudo nginx -t && systemctl status nginx      # the server in front of it
sudo systemctl restart volkit                # start it again
```

If the app started failing after a deploy, "Going back" below says how to return to the version before.

## The nightly backup

`volkit-backup.timer` copies the database every night to `/opt/volkit/backups/nightly-<date>.dump`
and keeps the last 14. The copies the deploy makes before a migration are counted apart, so neither
kind deletes the other's. A run that fails leaves no file and deletes none.
The staff read on the home page when the last one was made; "No backup since …" there means a night failed.
The copies stay on this server only: a copy somewhere else waits on the owner's decision.

```
systemctl list-timers volkit-backup.timer    # when it runs next
sudo systemctl start volkit-backup           # make one now
journalctl -u volkit-backup                  # what it said
```

## Three settings that are off until someone checks

They go in `/opt/volkit/vars.yml`, and the next deploy applies them. Empty turns them off again.

- **The shared cache** (`volkit_redis_url: redis://127.0.0.1:6379/1`). First: `redis-cli ping` says
  `PONG`, `systemctl is-enabled redis-server` says `enabled`, and `redis-cli -n 1 dbsize` says `0`
  (another app may use that number: take a free one). While it is set and Redis is down, pages fail.
- **HTTPS only** (`volkit_hsts_seconds`). First: `curl -sI http://<volkit_host>/` answers with a
  redirect to `https://`, and `curl -sI https://<volkit_host>/` with no certificate error. Start with
  `"300"`; after a week with no trouble, `"31536000"`. Digits only: with anything else the app does not start. A browser keeps the rule that long, whatever
  is changed here later.
- **The proxy in front** (`volkit_trusted_proxy`). The limit on the admin sign-in then counts each
  visitor and not everyone together. First, find the address nginx sees; when all visits come
  through one proxy, it is the one on nearly every line:
  `sudo awk '{print $1}' /var/log/nginx/access.log | sort | uniq -c | sort -rn | head`.
  Use the exact address, never a wide range: whoever is in it can say they are any visitor. The
  proxy must send `X-Forwarded-For` and not pass on one a visitor made up; Caddy does both by
  default.

## nginx

The deploy writes this app's site only, `/etc/nginx/sites-available/volkit`, once the new version is
running. When the file changed it asks `nginx -t` before the reload. If nginx refuses, the file that
was there is put back, the deploy fails with nginx's own words, and every site stays up.

## Going back

Before it migrates, the deploy copies the database to `/opt/volkit/backups/` (the last ten are kept).
`pg_dump` must be of the database server's version or newer: if the step fails, nothing was migrated.

To go back to an earlier version: put the database back first, then deploy the commit it was made
with. A nightly copy is put back the same way. **What was written after the copy was made is lost**,
so note down the requests on `/people/deletions/` first if the site still opens: an account deleted
since then comes back with the copy.

`pg_restore --clean` is not enough: it cannot drop a table that a newer table points at, so it leaves
half of each version, and the next deploy fails. Drop this app's tables and load the copy in one
transaction, as below. If anything fails, nothing has changed.

```
sudo systemctl stop volkit volkit-backup.timer
sudo ls -lt /opt/volkit/backups/                   # choose the copy, and note its name
sudo systemctl start volkit-backup                 # then copy today's state: the oldest nightly one goes, so not if you chose that one
sudo -i                                            # the rest as root, in one shell
umask 077
. /etc/volkit-backup.env                           # the owner's address, VOLKIT_BACKUP_URL
pg_restore --no-owner -f /root/volkit-restore.sql /opt/volkit/backups/<file>.dump
cat > /root/volkit-drop.sql <<'SQL'
DO $$ DECLARE t text; BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tableowner = current_user
  LOOP EXECUTE format('DROP TABLE public.%I CASCADE', t); END LOOP;
END $$;
SQL
psql "$VOLKIT_BACKUP_URL" -q -1 -o /dev/null -v ON_ERROR_STOP=1 -f /root/volkit-drop.sql -f /root/volkit-restore.sql && echo restored
rm /root/volkit-restore.sql /root/volkit-drop.sql  # it holds everything the database does
exit
sudo /usr/local/sbin/update-volkit <sha>           # starts the app again
sudo systemctl start volkit-backup.timer
```

Go on to the last three lines only after it said `restored`; the lines that begin with `NOTICE` are not errors.
If `psql` stops at `transaction_timeout`, delete that one line from `/root/volkit-restore.sql` and run `psql` again: the
tools are newer than the database server. The Deploy runs in GitHub Actions say which commit was running on the day of a
nightly copy. While `psql` runs, the address with its
password can be read with `ps` by whoever is signed in to the server. The next merge to `main` deploys
`main` again: revert what was wrong there first, or switch the Deploy workflow off in GitHub.
