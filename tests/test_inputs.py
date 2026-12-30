"""What a request says is read once, the same way for every endpoint."""

import pytest

from dashboard.inputs import limit_of


@pytest.mark.parametrize("asked, given", [
    ("3", 3), ("0", 1), ("-5", 1), ("99", 10), ("9" * 5000, 5), ("x", 5), ("", 5), ("1.5", 5), (None, 5)])
def test_a_limit_is_held_between_one_and_the_most(rf, asked, given):
    request = rf.get("/", {} if asked is None else {"limit": asked})
    assert limit_of(request, 5, 10) == given
