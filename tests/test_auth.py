import bcrypt
import pytest

from auth import hash_password, validate_email, validate_password, validate_username


def test_hash_password_is_bcrypt_and_verifies():
    h = hash_password("correct horse")
    assert h.startswith("$2b$")
    assert bcrypt.checkpw(b"correct horse", h.encode())
    assert not bcrypt.checkpw(b"wrong", h.encode())


def test_hash_password_is_salted():
    assert hash_password("same-password") != hash_password("same-password")


@pytest.mark.parametrize("pw", ["", "short", "1234567"])
def test_validate_password_rejects_short(pw):
    ok, msg = validate_password(pw)
    assert not ok and msg


def test_validate_password_accepts_eight_chars():
    assert validate_password("12345678") == (True, "")


@pytest.mark.parametrize("email", ["a@b.co", "first.last@example.com"])
def test_validate_email_accepts(email):
    assert validate_email(email)


@pytest.mark.parametrize("email", ["", "no-at-sign", "a@b", "a b@c.com"])
def test_validate_email_rejects(email):
    assert not validate_email(email)


@pytest.mark.parametrize("name", ["abc", "Kyle_01", "x" * 32])
def test_validate_username_accepts(name):
    assert validate_username(name)


@pytest.mark.parametrize("name", ["ab", "x" * 33, "has space", "emoji😀"])
def test_validate_username_rejects(name):
    assert not validate_username(name)


def test_db_ssl_setting_parses_truthy_values(monkeypatch):
    import config
    for value, expected in [("true", True), ("1", True), ("YES", True), ("", False), ("false", False)]:
        monkeypatch.setattr(config.st, "secrets", {"DB_SSL": value})
        assert config._db_ssl_on() is expected, value
