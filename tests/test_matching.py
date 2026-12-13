from datetime import date

from matching import MIN_AGE, age_on, haversine_km, is_adult, round_coord


TODAY = date(2026, 6, 1)


def test_age_on_before_birthday_this_year():
    assert age_on(date(2000, 6, 2), TODAY) == 25


def test_age_on_on_birthday():
    assert age_on(date(2000, 6, 1), TODAY) == 26


def test_age_on_none_birthdate():
    assert age_on(None, TODAY) is None


def test_is_adult_boundary():
    # Turns MIN_AGE today: adult. One day short: not.
    born_adult = date(TODAY.year - MIN_AGE, TODAY.month, TODAY.day)
    assert is_adult(born_adult, TODAY)
    assert not is_adult(date(TODAY.year - MIN_AGE + 1, TODAY.month, TODAY.day), TODAY)


def test_is_adult_false_without_birthdate():
    assert not is_adult(None, TODAY)


def test_haversine_zero_distance():
    assert haversine_km(18.0, -76.8, 18.0, -76.8) == 0


def test_haversine_kingston_to_st_ann_is_plausible():
    # Roughly 60–80 km apart.
    d = haversine_km(17.9712, -76.7936, 18.4239, -77.1745)
    assert 60 < d < 80


def test_round_coord_keeps_about_1km_precision():
    # Two decimal places: nearby points share a value, but the exact spot is not kept.
    assert round_coord(18.0034) == 18.0
    assert round_coord(18.0061) == 18.01
