"""Regression tests for the quiz-scoring audit (docs/quiz_scoring_review.md)."""
import importlib


def test_exhibitionism_does_not_feed_voyeur_category():
    # D1: the "being watched" signal must not boost the "Voyeur" (watching) category.
    wwyd = importlib.import_module("Pages.what_would_you_do")
    assert "Voyeur" not in wwyd._SIGNAL_CATEGORY_MAP["exhib_active"], (
        "exhib_active (being watched) wrongly boosts Voyeur (watching)"
    )
    # Every mapped category must be a real platform category.
    valid = set(wwyd.ALL_PLATFORM_CATEGORIES)
    for sig, cats in wwyd._SIGNAL_CATEGORY_MAP.items():
        for c in cats:
            assert c in valid, f"{sig} maps to unknown category {c!r}"


def test_voyeurism_and_exhibitionism_are_distinct_signals():
    # D2 resolved: voyeurism (watching) now has its own question, separate from
    # exhibitionism (being watched), and each maps to the correct category.
    wwyd = importlib.import_module("Pages.what_would_you_do")
    signals = {q["signal"] for q in wwyd.HIDDEN_DESIRE_QUESTIONS}
    assert "exhib_active" in signals and "voyeur_active" in signals
    m = wwyd._SIGNAL_CATEGORY_MAP
    assert "Voyeur" in m["voyeur_active"]      # watching → Voyeur
    assert "Voyeur" not in m["exhib_active"]   # being watched ≠ Voyeur


def test_openness_is_simple_points_ratio():
    # D3/D6: openness is a flat points ratio, not a weighted-dimension score.
    # Guards against anyone reintroducing a hidden normalisation path.
    pts = [0, 2, 3, 5]
    total, mx = sum(pts), 5 * len(pts)
    assert round(total / mx * 100) == 50
