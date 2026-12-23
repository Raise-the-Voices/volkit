"""Adding a person: one email, and they can start everywhere the team works.

An admin (the staff of this app, `is_staff`) gives an email. Three places then
know the person, each in its own records:

- this app: an account with that email, which their first LinkedTrust sign-in
  links to (auth.person_for, by verified email). An admin is staff here.
- the CRM (Odoo, read by Elm): an internal user with that email as login, who
  sees every lead. Elm signs them in with LinkedTrust and finds them by email.
  An admin can add users there too.
- the task board (Taiga): a member of the project. An admin is a project admin.

Each place is optional: its settings unset means that place is skipped, not an
error. A place that fails is reported by name and the others still happen. The
same email added twice changes nothing that is already right.

Many people added together share one `Batch`: what is the same for all of them is
asked once, and the page stops in time to say who was added.

The account here is one place of its own: `ensure_account` is what makes a
person able to sign in, and the team card uses it too (dashboard.members). So a
person put on the team can start here as well, and there is one way to make an
account, not two.
"""

import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction

from .board import _within, projects
from .models import Identity
from .logtext import without_emails
from .net import open_secret

log = logging.getLogger(__name__)

TIMEOUT = 10

# How long the page may take, in seconds. gunicorn kills a request at 30, and a page
# killed halfway does not say who was added. After PAGE_BUDGET no new person is
# started; the one already started has PAGE_GRACE more to finish.
PAGE_BUDGET = 20
PAGE_GRACE = 4
# The longest and the shortest wait for one answer on the page. A place that is down
# costs one PAGE_CALL_MAX, so both places down still leave time for the others.
PAGE_CALL_MAX = 5
PAGE_CALL_MIN = 1

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# How many addresses one add may carry. A page of names is a page of names;
# a thousand is a script wearing a page's clothes.
BATCH_LIMIT = 50

# The CRM's groups, by Odoo's own names for them.
CRM_GROUPS = ["base.group_user", "sales_team.group_sale_salesman_all_leads"]
CRM_ADMIN_GROUPS = ["sales_team.group_sale_manager", "base.group_erp_manager"]


class Refused(RuntimeError):
    """A place answered, and refused. Its own words are for the admin who pressed Add;
    they may quote the person's name or email, so the log gets `logged` instead."""

    def __init__(self, said, logged):
        super().__init__(said)
        self.logged = logged


@dataclass
class Step:
    place: str
    ok: bool
    said: str


class Batch:
    """People added together: what is asked once for all of them, and the time left.

    `seconds` is the time in all, for the page; without it (the command line) there
    is no limit but TIMEOUT for each answer. Made for one add, never kept after it."""

    def __init__(self, seconds=None):
        self._ends = None if seconds is None else time.monotonic() + seconds
        self._kept = {}

    def over(self):
        """Whether no new person should be started."""
        return self._ends is not None and time.monotonic() >= self._ends

    def wait(self):
        """How long the next answer may be waited for."""
        if self._ends is None:
            return TIMEOUT
        left = self._ends - time.monotonic()
        if left <= -PAGE_GRACE:
            raise TimeoutError("no time left; add this person again")
        return max(PAGE_CALL_MIN, min(PAGE_CALL_MAX, left))

    def once(self, what, ask):
        """The answer of `ask()`, asked the first time only.

        A failure is kept too, and raised for each person: a place that is down is
        named in every person's steps but waited for once."""
        if what not in self._kept:
            try:
                self._kept[what] = (ask(), None)
            except Exception as e:
                self._kept[what] = (None, e)
        answer, failed = self._kept[what]
        if failed:
            raise failed
        return answer


def parse_emails(text, limit=BATCH_LIMIT):
    """The emails in what an admin typed: one per line, or split by commas or spaces.
    Returns (emails, rejected, over).

    At most `limit` addresses are taken. What is over the limit is `over`: they
    are real addresses that did not go in, which is a different thing from an
    address that was never one, and the page says so."""
    good, bad = [], []
    for part in re.split(r"[\s,;]+", text or ""):
        part = part.strip().strip("<>").lower()
        if not part:
            continue
        (good if EMAIL.match(part) else bad).append(part)
    good = list(dict.fromkeys(good))
    over = good[limit:]
    return good[:limit], bad, over


def add_person(email, admin=False, skip_crm=False, skip_board=False, batch=None):
    """Make `email` a member everywhere this app knows of. Returns one Step per place.

    A place can be left out on purpose (`skip_crm`, `skip_board`), and a place
    whose settings are unset is left out on its own. Several people added together
    are given one `batch`."""
    batch = batch or Batch()
    email = email.strip().lower()
    steps = [ensure_account(email, admin)]
    for place, fn, on in (("CRM", _crm, crm_on()), ("Task board", _board, board_on())):
        if not on or (place == "CRM" and skip_crm) or (place == "Task board" and skip_board):
            continue
        try:
            steps.append(Step(place, True, fn(email, admin, batch)))
        except Exception as e:  # one place down must not stop the others
            log.warning("adding a person to %s failed: %s", place, _logged(e))
            steps.append(Step(place, False, _short(e)))
    return steps


def handoff_message(site, start_url, email):
    """The message an admin sends the person they added: what this is, where to
    go, and the email to sign in with. Plain text for the admin to copy. It
    says nothing about the CRM or the board: those places may be off, and the
    person finds them from the dashboard."""
    return (
        f"You have been added to {site}, the volunteer dashboard.\n"
        f"Open {start_url} and sign in with LinkedTrust using this exact email: {email}\n"
        f"{EXACT_EMAIL}"
    )


# Said in the page's lede and in every message, from here, so the two agree.
EXACT_EMAIL = ("With a different email you get a separate account and will not see "
               "your team or tasks.")


def _short(e):
    return (str(e) or e.__class__.__name__)[:200]


def _logged(e):
    """Why it failed, for the log: nothing that says who the person is."""
    return getattr(e, "logged", "") or without_emails(e)[:200] or e.__class__.__name__


def _answer(wait, ask):
    """`ask()`, given up on after `wait` seconds in all.

    urllib's own timeout is for each read and does not cover looking up the name, so
    a slow place could hold the page for longer."""
    try:
        return _within(wait, ask)
    except TimeoutError:
        raise TimeoutError("no answer in time") from None


# --- This app ---

def ensure_account(email, admin=False):
    """Make `email` able to sign in here, and say what happened.

    An account is made here, and the person's first LinkedTrust sign-in links
    to it by verified email (auth.person_for). No password is set, so the only
    way in is the sign-in.

    This is one place, and it is the place both ways of adding a person come
    through: the page at /people/ and the team card. A person put on the team
    can start here too.
    """
    try:
        return _account(email, admin)
    except Exception as e:  # this place down must not stop the others
        log.warning("adding a person to VolKit failed: %s", _logged(e))
        return Step("VolKit", False, _short(e))


def _account(email, admin):
    User = get_user_model()
    users = list(User.objects.filter(email__iexact=email)[:2])
    if len(users) > 1:
        return Step("VolKit", False, "two accounts have this email; fix it in /admin/")
    if users:
        if admin and _make_admin(users[0].pk):
            return Step("VolKit", True, "made an admin")
        return Step("VolKit", True, "already here")
    from .auth import free_username
    user = User.objects.create_user(username=free_username(User, email), email=email, is_staff=admin)
    user.set_unusable_password()
    user.save()
    return Step("VolKit", True, "added as an admin" if admin else "added")


def is_admin_email(email):
    """Whether this email is named an admin in VOLKIT_ADMIN_EMAILS."""
    return bool(email) and email.strip().lower() in settings.VOLKIT_ADMIN_EMAILS


# Each change of who is an admin locks the account first, so a person made an admin at
# /people/ is not lost to a sign-in or to sync_admins at the same moment.

@transaction.atomic
def _make_admin(user_id):
    """Make this person an admin because an admin said so. Whether they were not one.

    The mark goes, whether or not they were: they stay an admin without the setting."""
    user = get_user_model().objects.select_for_update().get(pk=user_id)
    user.identities.filter(admin_by_setting=True).update(admin_by_setting=False)
    if user.is_staff:
        return False
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    return True


@transaction.atomic
def admin_at_sign_in(user_id, email, sub):
    """Make VOLKIT_ADMIN_EMAILS true for the person signing in; whether they are staff now.

    `email` is the address the provider verified at this sign-in, or empty. Without one
    nobody is made an admin, and the stored address, which was verified before, says
    whether the setting still names them."""
    user = get_user_model().objects.select_for_update().get(pk=user_id)
    if not is_admin_email(email or user.email):
        _revoke(user)
    elif email and not user.is_staff:
        user.is_staff = True
        user.save(update_fields=["is_staff"])
        user.identities.filter(issuer=settings.OIDC_ISSUER, sub=sub).update(admin_by_setting=True)
    return user.is_staff


def _revoke(user):
    """Take back what the setting gave this (locked) person, and nothing else. A
    superuser stays an admin. Whether they stopped being one."""
    marked = user.identities.filter(admin_by_setting=True).update(admin_by_setting=False)
    if not marked or not user.is_staff or user.is_superuser:
        return False
    user.is_staff = False
    user.save(update_fields=["is_staff"])
    return True


def revoke_removed_admins():
    """Take admin away from the people VOLKIT_ADMIN_EMAILS made admins and no longer
    names. How many stopped being admins.

    The address compared is the one on the account: the last one verified. Someone who
    signed in with a listed address that belongs to a second account has another on
    theirs; they lose admin here and get it back at their next sign-in."""
    revoked = 0
    for user_id in set(Identity.objects.filter(admin_by_setting=True).values_list("user_id", flat=True)):
        with transaction.atomic():
            user = get_user_model().objects.select_for_update().filter(pk=user_id).first()
            if user and not is_admin_email(user.email):
                revoked += _revoke(user)
    return revoked


# --- The CRM: Odoo JSON-RPC ---

def crm_on():
    return all([settings.VOLKIT_CRM_URL, settings.VOLKIT_CRM_DB,
                settings.VOLKIT_CRM_USER, settings.VOLKIT_CRM_KEY])


def _rpc(service, method, *args, wait=TIMEOUT):
    body = json.dumps({"jsonrpc": "2.0", "method": "call",
                       "params": {"service": service, "method": method, "args": list(args)}}).encode()
    req = urllib.request.Request(f"{settings.VOLKIT_CRM_URL}/jsonrpc", body,
                                 {"Content-Type": "application/json"})

    def ask():
        with urllib.request.urlopen(req, timeout=wait) as r:
            return json.load(r)

    answer = _answer(wait, ask)
    if answer.get("error"):
        err = answer["error"]
        data = err.get("data") or {}
        raise Refused(data.get("message") or err.get("message") or "CRM error",
                      f"the CRM answered an error ({data.get('name') or err.get('code') or 'unnamed'})")
    return answer.get("result")


def _crm_uid(batch):
    """This app's own user in the CRM, signed in with its key."""
    uid = _rpc("common", "authenticate", settings.VOLKIT_CRM_DB, settings.VOLKIT_CRM_USER,
               settings.VOLKIT_CRM_KEY, {}, wait=batch.wait())
    if not uid:
        raise RuntimeError("the CRM refused this app's API key")
    return uid


def _crm(email, admin, batch):
    uid = batch.once("crm uid", lambda: _crm_uid(batch))

    def call(model, method, args, kw=None):
        return _rpc("object", "execute_kw", settings.VOLKIT_CRM_DB, uid, settings.VOLKIT_CRM_KEY,
                    model, method, args, kw or {}, wait=batch.wait())

    def group_ids():
        return [call("ir.model.data", "check_object_reference", xmlid.split("."))[1]
                for xmlid in CRM_GROUPS + (CRM_ADMIN_GROUPS if admin else [])]

    links = [[4, g] for g in batch.once(("crm groups", bool(admin)), group_ids)]
    had = call("res.users", "search_read", [[["login", "=ilike", email]]],
               {"fields": ["id", "active"], "limit": 1, "context": {"active_test": False}})
    if had:
        if not had[0]["active"]:
            return "turned off in the CRM; left off"
        call("res.users", "write", [[had[0]["id"]], {"groups_id": links}])
        return "admin" if admin else "already a user"
    vals = {"login": email, "email": email, "name": email.split("@")[0], "groups_id": links}
    partner = call("res.partner", "search_read", [[["email", "=ilike", email]]],
                   {"fields": ["id", "name"], "limit": 1})
    if partner:
        vals.update(partner_id=partner[0]["id"], name=partner[0]["name"])
    call("res.users", "create", [vals], {"context": {"no_reset_password": True}})
    return "added as an admin" if admin else "added"


# --- The task board: Taiga ---

def members_project():
    """The one project of the task board that new members are added to: its id
    or its slug, or nothing.

    The setting for it names it. Unset, a deployment that shows the work of
    one project adds members to that same project, as it always did. A
    deployment that shows the work of several has no single project to add to,
    and this app does not pick one: nobody is added to the board then."""
    named = settings.VOLKIT_TASK_BOARD_MEMBERS_PROJECT.strip()
    if named:
        return named
    shown = projects()
    return shown[0] if len(shown) == 1 else ""


def board_on():
    return all([settings.VOLKIT_TASK_BOARD_URL, members_project(),
                settings.VOLKIT_TASK_BOARD_AUTH])


def _taiga(method, path, payload=None, wait=TIMEOUT):
    url = settings.VOLKIT_TASK_BOARD_URL.rstrip("/") + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data, method=method, headers={
        "Content-Type": "application/json", "Accept": "application/json",
        "Authorization": settings.VOLKIT_TASK_BOARD_AUTH,
        "x-disable-pagination": "1",
    })

    def ask():
        try:
            with open_secret(req, wait) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise Refused(f"task board answered {e.code}: {e.read()[:200].decode(errors='replace')}",
                          f"task board answered {e.code}")

    return _answer(wait, ask)


def _project_id(batch):
    ref = members_project()
    if ref.isdigit():
        return int(ref)
    return _taiga("GET", "/api/v1/projects/by_slug?" + urllib.parse.urlencode({"slug": ref}),
                  wait=batch.wait())["id"]


def _board(email, admin, batch):
    def read(path):
        return _taiga("GET", path, wait=batch.wait())

    project = batch.once("board project", lambda: _project_id(batch))
    members = batch.once("board members", lambda: list(read(f"/api/v1/memberships?project={project}")))
    for m in members:
        if (m.get("user_email") or m.get("email") or "").lower() == email:
            if admin and not m.get("is_admin"):
                _taiga("PATCH", f"/api/v1/memberships/{m['id']}", {"is_admin": True}, wait=batch.wait())
                m["is_admin"] = True
                _forget_roster(email)
                return "made a project admin"
            return "already a member"
    roles = batch.once("board roles", lambda: read(f"/api/v1/roles?project={project}"))
    wanted = settings.VOLKIT_TASK_BOARD_ROLE.lower()
    role = next((r for r in roles if r.get("name", "").lower() == wanted), None) or (roles[0] if roles else None)
    if not role:
        raise RuntimeError("the project has no roles")
    made = _taiga("POST", "/api/v1/memberships", {
        "project": project, "role": role["id"], "username": email, "is_admin": bool(admin)},
        wait=batch.wait())
    # The list was read before this person was on it, and it is not read again.
    members.append({"id": (made or {}).get("id"), "user_email": email, "is_admin": bool(admin)})
    _forget_roster(email)
    return f"added as {role['name']}" + (", project admin" if admin else "")


def _forget_roster(email):
    """Let go of the roster this app holds for this address.

    The board changed: the copy this app holds is the old one, and is let go
    so the next read asks the board again. Without this the team card shows
    the roster as it was, for as long as the cache keeps it.
    """
    from .team import forget
    forget(email)
