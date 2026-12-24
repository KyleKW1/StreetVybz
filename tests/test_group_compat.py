"""Group-compatibility logic: aggregate-only, fantasy≠willingness, no leakage."""
import matching as M


def _p(**sig):
    return {"signals": sig, "has_quiz": True}


def test_signal_qid_map_matches_questions():
    from Pages.what_would_you_do import HIDDEN_DESIRE_QUESTIONS
    want = {q["signal"]: q["id"] for q in HIDDEN_DESIRE_QUESTIONS}
    assert M.HD_SIGNAL_TO_QID == want


def test_classify_answer():
    assert M.classify_answer("nope") == M.NOT_INTERESTED
    assert M.classify_answer("maybe") == M.CURIOUS
    assert M.classify_answer("yes") == M.INTERESTED
    assert M.classify_answer("strongly") == M.STRONG
    assert M.classify_answer(None) == M.NOT_ASSESSED
    assert M.classify_answer("???") == M.NOT_ASSESSED


def _cat(res, key):
    return next(c for c in res["categories"] if c["key"] == key)


def test_mutual_interest_when_all_positive():
    res = M.group_compatibility([_p(group_sex="interested"),
                                 _p(group_sex="strong"),
                                 _p(group_sex="interested")])
    assert _cat(res, "group_sex")["status"] == "mutual_interest"


def test_incomplete_when_someone_missing_the_signal():
    res = M.group_compatibility([_p(group_sex="interested"),
                                 _p(exhib_active="interested"),  # no group_sex
                                 _p(group_sex="strong")])
    assert _cat(res, "group_sex")["status"] == "incomplete"


def test_sharing_and_config_always_not_assessed():
    # These have no quiz question, so they can never be inferred.
    res = M.group_compatibility([_p(group_sex="interested"), _p(group_sex="interested"),
                                 _p(group_sex="interested")])
    assert _cat(res, "partner_sharing")["status"] == "not_assessed"
    assert _cat(res, "group_config")["status"] == "not_assessed"


def test_voyeurism_is_now_assessable():
    res = M.group_compatibility([_p(voyeur_active="interested"),
                                 _p(voyeur_active="strong"),
                                 _p(voyeur_active="interested")])
    assert _cat(res, "voyeurism")["status"] == "mutual_interest"


def test_watch_be_watched_complement_three_plus_only():
    trio = M.group_compatibility([_p(voyeur_active="strong", exhib_active="not_interested"),
                                  _p(voyeur_active="not_interested", exhib_active="strong"),
                                  _p(voyeur_active="not_interested", exhib_active="not_interested")])
    assert any(c["key"] == "watch_be_watched" and c["status"] == "complementary"
               for c in trio["categories"])
    pair = M.group_compatibility([_p(voyeur_active="strong", exhib_active="not_interested"),
                                  _p(voyeur_active="not_interested", exhib_active="strong")])
    assert not any(c["key"] == "watch_be_watched" for c in pair["categories"])


def test_willingness_never_inferred():
    res = M.group_compatibility([_p(group_sex="strong"), _p(group_sex="strong"),
                                 _p(group_sex="strong")])
    assert res["willingness"]["status"] == "not_assessed"


def test_complementary_control_only_for_three_plus():
    trio = M.group_compatibility([_p(dom_active="interested", sub_active="not_interested"),
                                  _p(dom_active="not_interested", sub_active="interested"),
                                  _p(dom_active="not_interested", sub_active="not_interested")])
    assert _cat(trio, "control")["status"] == "complementary"
    # In a pair, the asymmetric fact would identify the other person → suppressed.
    pair = M.group_compatibility([_p(dom_active="interested", sub_active="not_interested"),
                                  _p(dom_active="not_interested", sub_active="interested")])
    assert _cat(pair, "control")["status"] != "complementary"


def test_boundary_conflict_only_for_three_plus():
    trio = M.group_compatibility([_p(exhib_active="strong"),
                                  _p(exhib_active="not_interested"),
                                  _p(exhib_active="interested")])
    assert _cat(trio, "exhibitionism")["status"] == "boundary_conflict"
    pair = M.group_compatibility([_p(exhib_active="strong"), _p(exhib_active="not_interested")])
    # A pair never gets a conflict flag that points at the one other person.
    assert _cat(pair, "exhibitionism")["status"] in ("no_mutual",)


def test_shared_curiosity():
    res = M.group_compatibility([_p(group_sex="curious"),
                                 _p(group_sex="curious"),
                                 _p(group_sex="interested")])
    assert _cat(res, "group_sex")["status"] == "shared_curiosity"


def test_mutual_pass_is_a_shared_boundary():
    res = M.group_compatibility([_p(group_sex="not_interested")] * 3)
    assert _cat(res, "group_sex")["status"] == "mutual_pass"


def test_fewer_than_two_with_quiz_is_not_assessed():
    res = M.group_compatibility([_p(group_sex="interested"),
                                 {"signals": {}, "has_quiz": False}])
    assert res["with_quiz"] == 1
    assert _cat(res, "group_sex")["status"] == "not_assessed"


def test_result_never_contains_per_person_answers():
    profs = [_p(group_sex="strong"), _p(group_sex="not_interested"), _p(group_sex="curious")]
    res = M.group_compatibility(profs)
    import json
    blob = json.dumps(res)
    # No raw classification tokens leak into the aggregate payload.
    for tok in ("strong", "not_interested", "curious", "interested"):
        assert tok not in blob, f"{tok!r} leaked into aggregate result"
