"""The fixtures the tests share: the people a test acts on."""

import pytest
from django.contrib.auth import get_user_model


@pytest.fixture
def person(db):
    """A person signed in to this app."""
    return get_user_model().objects.create_user(username="a@example.com", email="a@example.com")


@pytest.fixture
def other(db):
    """Another person, for the checks that one person's data is not another's."""
    return get_user_model().objects.create_user(username="s@example.com", email="s@example.com")
