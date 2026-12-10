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


@pytest.fixture
def person(db):
    """A person signed in to this app."""
    return get_user_model().objects.create_user(username="a@example.com", email="a@example.com")


@pytest.fixture
def other(db):
    """Another person, for the checks that one person's data is not another's."""
    return get_user_model().objects.create_user(username="s@example.com", email="s@example.com")


@pytest.fixture
def editor(db):
    """Someone who may change the tasks and the posts."""
    return get_user_model().objects.create_user(
        username="e@example.com", email="e@example.com", is_staff=True)
