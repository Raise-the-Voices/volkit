"""What the tests share: the people a test acts on, and the headers a card sends."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache

# A write from a card on another origin: the header the browser sends after a
# CORS preflight, and the origin it comes from.
EMBED = {"HTTP_X_EMBED": "1", "HTTP_ORIGIN": "https://cards.example"}


@pytest.fixture(autouse=True)
def empty_cache():
    """The cache starts empty for every test.

    A read that is cached answers the next test from the cache, and the test
    that follows sees an answer nobody gave it."""
    cache.clear()
    yield
    cache.clear()


def finished_list(user):
    """Write down that this person has finished the onboarding list.

    The dashboard is where a volunteer lands once the list is done, so a test
    that reads the dashboard needs one. The list is finished the way a person
    finishes it: a tick at a time, so the row is the one the card writes.
    """
    from dashboard.models import OnboardingState
    from dashboard.onboarding import onboarding_list
    steps, _ = onboarding_list()
    OnboardingState.objects.create(user=user, done=[s["id"] for s in steps])
    return user


def called(user, name):
    """Give a person a name of their own: without one, others are told none."""
    user.first_name = name
    user.save(update_fields=["first_name"])
    return user


@pytest.fixture
def person(db):
    """A person signed in to this app."""
    return get_user_model().objects.create_user(username="a@example.com", email="a@example.com")


@pytest.fixture
def started(db):
    """A volunteer who has finished the onboarding list."""
    user = get_user_model().objects.create_user(username="v@example.com", email="v@example.com")
    return finished_list(user)


@pytest.fixture
def other(db):
    """Another person, for the checks that one person's data is not another's."""
    return get_user_model().objects.create_user(username="s@example.com", email="s@example.com")


@pytest.fixture
def editor(db):
    """Someone who may change the tasks and the posts.

    The staff of this app are volunteers too: they work on the same dashboard,
    so their list is finished too and they land on it.
    """
    user = get_user_model().objects.create_user(
        username="e@example.com", email="e@example.com", is_staff=True)
    return finished_list(user)


@pytest.fixture
def counted_by_tasks(db):
    """Case Advocate read by its tasks. It starts with levels (migration 0030), so a file that is
    about the certificate counted by tasks takes them off. The levels have their own files
    (tests/test_certificate_levels_*.py, tests/test_case_advocate_levels_migration.py)."""
    from dashboard.models import Certificate
    Certificate.objects.filter(slug="case-advocate").update(
        silver_points=None, gold_points=None, platinum_points=None)


@pytest.fixture(autouse=True)
def no_claim_limits(request, monkeypatch):
    """Most tests take several tasks for one person and are about something else.
    A test of the limits themselves is marked `claim_limits` and has the real ones."""
    if not request.node.get_closest_marker("claim_limits"):
        monkeypatch.setattr("dashboard.claimlimits.limits", lambda: (0, 0))
