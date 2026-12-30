"""docs/privacy.md says what is kept about people, so a table that holds something about a
person is named there from the day it is added."""

from pathlib import Path

from django.contrib.auth import get_user_model

PAGE = Path(__file__).resolve().parents[1] / "docs" / "privacy.md"


def test_every_table_about_a_person_is_on_the_privacy_page():
    said = PAGE.read_text()
    tables = {link.related_model for link in get_user_model()._meta.related_objects}
    ours = {t.__name__ for t in tables if t._meta.app_label == "dashboard"}
    assert "TaskClaim" in ours and [name for name in sorted(ours) if f"`{name}`" not in said] == []
