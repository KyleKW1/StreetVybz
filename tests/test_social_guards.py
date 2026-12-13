from datetime import date

import pytest

import social_db


ADULT = date(1990, 1, 1)
MINOR = date(date.today().year - 16, 1, 1)


@pytest.fixture
def db(monkeypatch):
    """Fake the profile lookups and writes so the guards run without MySQL."""
    state = {"birthdates": {}, "writes": []}

    def fake_fetchone(sql, params=()):
        return {"birthdate": state["birthdates"].get(params[0])}

    def fake_write(sql, params=()):
        state["writes"].append((sql, params))
        return 1

    monkeypatch.setattr(social_db, "_fetchone", fake_fetchone)
    monkeypatch.setattr(social_db, "_write", fake_write)
    return state


def test_is_adult_user(db):
    db["birthdates"] = {1: ADULT, 2: MINOR}
    assert social_db.is_adult_user(1)
    assert not social_db.is_adult_user(2)
    assert not social_db.is_adult_user(3)  # no profile


def test_save_profile_refuses_minor_birthdate(db):
    assert social_db.save_profile(2, {"birthdate": MINOR}) is False
    assert db["writes"] == []


def test_save_profile_accepts_adult_birthdate(db):
    assert social_db.save_profile(1, {"birthdate": ADULT, "city": "Kingston"})
    sql, params = db["writes"][-1]
    assert "birthdate" in sql and ADULT in params


def test_birthdate_cannot_change_once_set(db):
    db["birthdates"] = {1: ADULT}
    assert social_db.save_profile(1, {"birthdate": date(1970, 1, 1), "city": "Kingston"})
    sql, params = db["writes"][-1]
    assert "birthdate" not in sql and date(1970, 1, 1) not in params


def test_minor_birthdate_is_ignored_once_adult_birthdate_is_set(db):
    db["birthdates"] = {1: ADULT}
    assert social_db.save_profile(1, {"birthdate": MINOR, "city": "Kingston"})
    assert MINOR not in db["writes"][-1][1]


def test_reports_to_hide_is_three():
    assert social_db.REPORTS_TO_HIDE == 3
    assert "< 3" in social_db._NOT_REPORTED
