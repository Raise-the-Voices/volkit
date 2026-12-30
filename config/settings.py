"""Settings for VolKit, a dashboard app. Every value comes from the environment;
.env.example lists them. Names shared across pieces are in CONTRACT.md section 10."""

import os
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent
env = environ.Env()
if not os.environ.get("RUNNING_TESTS"):
    environ.Env.read_env(BASE_DIR / ".env")  # tests never read a developer's .env

SITE_NAME = env("SITE_NAME", default="VolKit").strip() or "VolKit"
SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

INSTALLED_APPS = [
    "dashboard.adminsite.VolKitAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "linkedtrust_auth",
    "dashboard",
    "ghost",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "dashboard.security.ScriptPolicyMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "dashboard.context.volkit",
            ],
        },
    },
]

# A worker keeps its connection for a minute instead of opening one for every request, and
# asks whether it still answers before it is used, so a database that was restarted costs
# nobody a failed page. What DATABASE_URL itself says about either wins.
DATABASES = {"default": {"CONN_MAX_AGE": 60, "CONN_HEALTH_CHECKS": True, **env.db("DATABASE_URL")}}

# The only password in this app is a superuser's, for /admin/. Everyone else signs in with
# LinkedTrust and has no usable password.
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
# In development the stylesheet a browser holds must not outlive the file it
# came from: Django's own static handler sends no cache headers, so a browser
# keeps the copy it has and a changed file shows up minutes later, or not at
# all. WhiteNoise serves the files from the app's own directories and asks the
# browser to check again on every reload. The development server runs with
# --nostatic, or Django's handler answers first.
WHITENOISE_USE_FINDERS = DEBUG
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- The cache ---
# The board is read over the network and its answer is kept for a minute, so
# the cache is shared: gunicorn runs two workers, and a cache that lives in one
# worker's memory leaves the other worker reading the board for itself. Redis
# is that shared place.
# Unset: the cache is this process's own memory. Fine for one process and for
# the tests; two workers would each keep their own copy.
VOLKIT_REDIS_URL = env("VOLKIT_REDIS_URL", default="").strip()
if VOLKIT_REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": VOLKIT_REDIS_URL,
            "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
            "KEY_PREFIX": "volkit",
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "volkit",
        }
    }

# Django's default prints nothing when DEBUG is off, so a 500 left no trace. To the console,
# which the service's journal keeps.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    # No line in the log holds an email address (dashboard/logtext.py).
    "formatters": {"no_email": {"()": "dashboard.logtext.NoEmailFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "no_email"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {"django": {"handlers": ["console"], "level": "WARNING", "propagate": False}},
}

# Sessions: host-only, HttpOnly, Lax (CONTRACT.md section 5).
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SAMESITE = "Lax"
# Three days from the sign-in, then the person signs in again: a lost or shared device does not
# stay signed in for long.
SESSION_COOKIE_AGE = 3 * 24 * 60 * 60
# Named per app, so pieces on one host (localhost ports in development) keep separate sessions.
SESSION_COOKIE_NAME = "volkit_session"
CSRF_COOKIE_NAME = "volkit_csrftoken"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# HTTP Strict Transport Security, in seconds. Unset (0) means off: turn it on only once the whole
# site answers over HTTPS, because a browser keeps the rule for that long.
SECURE_HSTS_SECONDS = int(env("VOLKIT_HSTS_SECONDS", default="").strip() or 0)

# --- Sign-in (CONTRACT.md section 1) ---
OIDC_ISSUER = env("OIDC_ISSUER", default="https://live.linkedtrust.us").rstrip("/")
AUTH_PROVIDERS = env.list("AUTH_PROVIDERS", default=["linkedtrust"])
LINKEDTRUST_URL = OIDC_ISSUER
LINKEDTRUST_CLIENT_ID = env("OIDC_CLIENT_ID")
LINKEDTRUST_CLIENT_SECRET = env("OIDC_CLIENT_SECRET")
LINKEDTRUST_SCOPES = "openid email profile trust"
# Publishing a claim when staff issue a certificate (dashboard/linkedtrust.py). Off unless the
# client id, the secret and the address are all set. The address falls back to the sign-in's.
VOLKIT_LINKEDTRUST_CLIENT_ID = env("VOLKIT_LINKEDTRUST_CLIENT_ID", default="").strip()
VOLKIT_LINKEDTRUST_CLIENT_SECRET = env("VOLKIT_LINKEDTRUST_CLIENT_SECRET", default="").strip()
VOLKIT_LINKEDTRUST_URL = env("VOLKIT_LINKEDTRUST_URL", default="").strip().rstrip("/") or LINKEDTRUST_URL
LOGIN_URL = "/auth/login/"

# --- Pieces that embed this dashboard app's cards or read its API (CONTRACT.md section 5) ---
EMBED_ORIGINS = env.list("EMBED_ORIGINS", default=[])
CORS_ALLOWED_ORIGINS = EMBED_ORIGINS
CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r"^/api/"
from corsheaders.defaults import default_headers  # noqa: E402

CORS_ALLOW_HEADERS = [*default_headers, "x-embed"]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["dashboard.security.EmbedSessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PARSER_CLASSES": [
        "dashboard.inputs.BoundedJSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

# --- VolKit's own settings. Unset: that card is off. ---
# The Ghost site (raisethevoices.org). Content key: published posts. Admin key
# ("id:secret"): each person's own drafts, matched by their email.
VOLKIT_GHOST_URL = env("VOLKIT_GHOST_URL", default="").rstrip("/")
VOLKIT_GHOST_CONTENT_KEY = env("VOLKIT_GHOST_CONTENT_KEY", default="")
VOLKIT_GHOST_ADMIN_KEY = env("VOLKIT_GHOST_ADMIN_KEY", default="")
# The task board: the app that holds the tasks a volunteer is given, and the
# project they are a member of: it holds the team and their roles. Unset: the
# "Your team" card is off, and the board is not in the nav.
VOLKIT_TASK_BOARD_URL = env("VOLKIT_TASK_BOARD_URL", default="").strip()
# Where the task board's own pages are: the address a browser follows, which is
# not the API's address. Unset: a task's link is built from the API's address,
# so a task always has a link.
VOLKIT_TASK_BOARD_WEB_URL = env("VOLKIT_TASK_BOARD_WEB_URL", default="").strip()
# The projects on the task board whose tasks this app shows: a comma-separated
# list, each an id or a slug. The board holds the tasks; this app reads them
# and shows what they say. Only these projects are read. Unset: no board tasks
# are read, and the "Do this next" card shows only this app's own list.
VOLKIT_TASK_BOARD_PROJECT = env("VOLKIT_TASK_BOARD_PROJECT", default="").strip()
# A tag that narrows the board's work further: optional. Set, only tasks and
# stories that carry it are shown. Empty, which is the default: no filter on
# tags, and the list of projects above decides what is shown.
VOLKIT_TASK_BOARD_TAG = env("VOLKIT_TASK_BOARD_TAG", default="").strip()
# The one project of the task board that "Add people" and the team card add
# members to: its id or its slug. Unset: the project in VOLKIT_TASK_BOARD_PROJECT
# when that holds exactly one; when it holds several, nobody is added to the board.
VOLKIT_TASK_BOARD_MEMBERS_PROJECT = env("VOLKIT_TASK_BOARD_MEMBERS_PROJECT", default="").strip()
# The cases app. Its own sign-in; the card is a link until it signs in with LinkedTrust.
VOLKIT_CASES_URL = env("VOLKIT_CASES_URL", default="").rstrip("/")
# The cases app's own front page, for a volunteer to go to. The address above is
# where its API lives, and an API is not a page a person can read. Unset: the
# Cases place is left out of the nav.
VOLKIT_CASES_PAGE = env("VOLKIT_CASES_PAGE", default="").strip()
# Who a volunteer asks for help with a task, and the team chat where they can.
# Unset: the "Do this next" section shows no help line.
VOLKIT_HELP_NAME = env("VOLKIT_HELP_NAME", default="").strip()
VOLKIT_TEAM_CHAT_URL = env("VOLKIT_TEAM_CHAT_URL", default="").strip()
# --- Adding people (dashboard/people.py). Each place unset: that place is skipped. ---
# Emails made admins (staff here) when they sign in, e.g. the coordinators.
VOLKIT_ADMIN_EMAILS = [e.strip().lower() for e in env.list("VOLKIT_ADMIN_EMAILS", default=[]) if e.strip()]
# The CRM (Odoo, read by Elm): its address, database, and an API user that may add users.
VOLKIT_CRM_URL = env("VOLKIT_CRM_URL", default="").rstrip("/")
VOLKIT_CRM_DB = env("VOLKIT_CRM_DB", default="").strip()
VOLKIT_CRM_USER = env("VOLKIT_CRM_USER", default="").strip()
VOLKIT_CRM_KEY = env("VOLKIT_CRM_KEY", default="").strip()
# The task board's Authorization header for a project admin ("Bearer <token>" or
# "Application <token>"), and the role a new member gets (unset: the project's first role).
# The "Your team" card sends this role too, and adds nobody while it is unset.
# It speaks to the board's own API as a project admin, and writes a membership
# straight to Taiga. This is what /people/ uses.
VOLKIT_TASK_BOARD_AUTH = env("VOLKIT_TASK_BOARD_AUTH", default="").strip()
VOLKIT_TASK_BOARD_ROLE = env("VOLKIT_TASK_BOARD_ROLE", default="").strip()
# The shared secret this app and the task board were given, for putting a person
# on the team from the "Your team" card: it is sent as X-Volkit-Token, and the
# board writes the membership itself. Unset: nobody may be added to a team, and
# the board is only read.
#
# The two are different things and both are wanted: AUTH speaks to the board's
# API as a project admin and writes to Taiga itself, TOKEN asks the board to do
# the writing on our behalf.
VOLKIT_TASK_BOARD_TOKEN = env("VOLKIT_TASK_BOARD_TOKEN", default="").strip()
# The site's own pages the footer links to: who runs it and how to reach them, and what is
# kept about a person. Each https; unset (or not https), its link is left out.
VOLKIT_ABOUT_URL = env("VOLKIT_ABOUT_URL", default="").strip()
VOLKIT_PRIVACY_URL = env("VOLKIT_PRIVACY_URL", default="").strip()
# Where a signed-in person says what went wrong: a chat channel or a form, https. Unset: no link.
VOLKIT_FEEDBACK_URL = env("VOLKIT_FEEDBACK_URL", default="").strip()
# This app's public address, for the link an admin sends a new person. Unset: this request's own.
VOLKIT_PUBLIC_URL = env("VOLKIT_PUBLIC_URL", default="").rstrip("/")
