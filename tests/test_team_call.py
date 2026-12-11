"""The next call: the date a weekly schedule works out to.

The schedule is a weekday and a time in UTC. The date depends on when the
person is reading, so it is worked out on the server's clock, and the clock is
asked for in the test.
"""

from datetime import datetime, timezone

import pytest

from dashboard.team import _next_call, _occurrence


def at(year, month, day, hour=0, minute=0):
    """A moment in time, in UTC."""
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


A_CALL = {"weekday": "thu", "time": "18:00"}


# --- the schedule the board sends -----------------------------------------

def test_the_schedule_is_kept():
    """The board sends a schedule: the weekday and the time in UTC."""
    sent = {"next_call": {"weekday": "thu", "time": "18:00"}}
    assert _next_call(sent) == {"weekday": "thu", "time": "18:00"}


def test_only_the_schedule_is_kept():
    """A field the board sends that was not expected is dropped."""
    sent = {"next_call": {"weekday": "thu", "time": "18:00",
                          "attendees": ["a@example.org"]}}
    assert set(_next_call(sent)) == {"weekday", "time"}


def test_the_day_is_written_in_one_spelling():
    """The board writes the day in lower case; it is kept that way."""
    sent = {"next_call": {"weekday": "THU", "time": "18:00"}}
    assert _next_call(sent)["weekday"] == "thu"


@pytest.mark.parametrize("weekday", ["xyz", "", "thursday", "1", "t"])
def test_a_day_that_is_not_a_day_is_no_schedule(weekday):
    sent = {"next_call": {"weekday": weekday, "time": "18:00"}}
    assert _next_call(sent) is None


@pytest.mark.parametrize("time", ["25:00", "18:60", "18", "18:00:00", "aa:bb",
                                  "", "-1:00"])
def test_a_time_that_is_not_a_time_is_no_schedule(time):
    sent = {"next_call": {"weekday": "thu", "time": time}}
    assert _next_call(sent) is None


def test_the_time_is_written_in_one_spelling():
    """The board writes the time as hours and minutes, both in two digits."""
    sent = {"next_call": {"weekday": "thu", "time": "8:05"}}
    assert _next_call(sent)["time"] == "08:05"


def test_no_call_is_no_schedule():
    assert _next_call({"next_call": None}) is None
    assert _next_call({}) is None


def test_a_call_that_is_not_an_object_is_no_schedule():
    assert _next_call({"next_call": "thu,18:00"}) is None


# --- the date the schedule works out to ------------------------------------

def test_the_call_is_on_its_weekday():
    """A call on Thursday, read on a Friday, is on the Thursday to come."""
    got = _occurrence(A_CALL, at(2026, 12, 11, 9, 0))
    assert got["date"] == "2026-12-17"


def test_the_call_is_today_when_it_has_not_gone_by():
    """Read on the day of the call, before the call: it is today."""
    got = _occurrence(A_CALL, at(2026, 12, 10, 9, 0))
    assert got["date"] == "2026-12-10"
    assert got["today"] == "2026-12-10"


def test_the_call_is_next_week_when_todays_has_gone_by():
    """Read on the day of the call, after it: the next one is a week away."""
    got = _occurrence(A_CALL, at(2026, 12, 10, 19, 0))
    assert got["date"] == "2026-12-17"


def test_the_call_is_next_week_when_it_has_just_gone_by():
    """The call is at the hour, and the hour is what is read."""
    got = _occurrence(A_CALL, at(2026, 12, 10, 18, 0))
    assert got["date"] == "2026-12-17"


def test_the_call_is_a_week_away_when_it_is_a_week_away():
    """Read on the day of the call, a minute before it: it is today."""
    got = _occurrence(A_CALL, at(2026, 12, 10, 17, 59))
    assert got["date"] == "2026-12-10"


def test_a_week_ahead_is_seven_days():
    """A call on Monday, read on a Tuesday, is six days away."""
    got = _occurrence({"weekday": "mon", "time": "18:00"}, at(2026, 12, 8, 9, 0))
    assert got["date"] == "2026-12-14"


def test_a_week_behind_is_seven_days():
    """A call on Sunday, read on a Monday, is six days away."""
    got = _occurrence({"weekday": "sun", "time": "18:00"}, at(2026, 12, 7, 9, 0))
    assert got["date"] == "2026-12-13"


def test_the_call_crosses_a_month():
    """The month turns over between today and the call."""
    # Friday the 29th of January 2027: the Thursday to come is in February.
    got = _occurrence(A_CALL, at(2027, 1, 29, 9, 0))
    assert got["date"] == "2027-02-04"


def test_the_call_crosses_a_year():
    """The year turns over between today and the call."""
    # Wednesday the 30th of December 2026: the Thursday to come is still in
    # 2026, and the one after it is in 2027.
    got = _occurrence(A_CALL, at(2026, 12, 30, 9, 0))
    assert got["date"] == "2026-12-31"
    # Read after that Thursday's call has gone by, the next one is in 2027.
    got = _occurrence(A_CALL, at(2026, 12, 31, 19, 0))
    assert got["date"] == "2027-01-07"


def test_the_time_of_the_call_is_the_time_of_the_schedule():
    got = _occurrence(A_CALL, at(2026, 12, 11, 9, 0))
    assert got["time"] == "18:00"


def test_today_is_the_day_the_schedule_is_read_on():
    """The day the card says "today" is the day it was read."""
    got = _occurrence(A_CALL, at(2026, 12, 11, 9, 0))
    assert got["today"] == "2026-12-11"


def test_no_schedule_is_no_date():
    assert _occurrence(None, at(2026, 12, 11, 9, 0)) is None


def test_a_schedule_that_cannot_be_read_is_no_date():
    got = _occurrence({"weekday": "thu", "time": "noon"}, at(2026, 12, 11, 9, 0))
    assert got is None
