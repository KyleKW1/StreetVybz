import random

import wwyd_scenarios as ws


def test_audience_mapping():
    assert ws._audience({"relationship_status": "partnered"}) == "partnered"
    assert ws._audience({"relationship_status": "married"}) == "partnered"
    assert ws._audience({"relationship_status": "poly"}) == "open"
    assert ws._audience({}) == "single"
    assert ws._audience(None) == "single"


def test_fallback_scenarios_are_distinct_and_strip_audience_tag():
    random.seed(1)
    picked = ws._fallback_scenarios(5)
    titles = [s["title"] for s in picked]
    assert len(titles) == len(set(titles))
    assert all("who" not in s for s in picked)


def test_fallback_scenarios_respect_exclusions():
    random.seed(2)
    excluded = [s["title"] for s in ws._FALLBACK_SCENARIOS][:-3]
    picked = ws._fallback_scenarios(3, exclude_titles=excluded)
    assert not {s["title"] for s in picked} & set(excluded)


def test_single_audience_never_gets_partner_only_scenarios():
    random.seed(3)
    picked = ws._fallback_scenarios(len(ws._FALLBACK_SCENARIOS), audience="single")
    partner_only = {f["title"] for f in ws._FALLBACK_SCENARIOS if f.get("who") == "partnered"}
    assert not {s["title"] for s in picked} & partner_only


def test_openai_client_has_timeout_and_one_retry():
    client = ws._openai_client("sk-test")
    assert client.timeout == ws.OPENAI_TIMEOUT_SECS
    assert client.max_retries == 1


def test_get_client_needs_a_key(monkeypatch):
    monkeypatch.setattr(ws.st, "secrets", {})
    import pytest
    with pytest.raises(RuntimeError):
        ws._get_client()


def test_get_scenarios_does_not_wait_long_when_batch_not_ready(monkeypatch):
    import time as _t
    monkeypatch.setattr(ws, "_ensure_prefetch_started", lambda audiences=(): None)
    monkeypatch.setattr(ws.st, "session_state", {"wwyd_profile": {}}, raising=False)
    monkeypatch.setitem(ws._prefetch_result, "single", "loading")
    start = _t.time()
    out = ws.get_scenarios()
    assert _t.time() - start < ws.SCENARIO_WAIT_SECS + 1
    assert len(out) == ws.SCENARIO_COUNT
    ws._prefetch_result.pop("single", None)
