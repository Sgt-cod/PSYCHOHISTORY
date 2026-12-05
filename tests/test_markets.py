import json
from datetime import datetime, timezone
import pytest
from engine import forecaster, markets, probability, storage
from tests.conftest import FakeResp, FakeSession
from tests.test_analysis import PostSession, gem, NOW
from tests.test_forecaster import seed_ai_world, proposal

KALSHI = {"events": [{"event_ticker": "KXTW", "series_ticker": "KXTW", "title": "Will China invade Taiwan?", "markets": [
    {"ticker": "KXTW-27", "market_type": "binary", "yes_sub_title": "Before mid 2027", "yes_bid_dollars": "0.03", "yes_ask_dollars": "0.05",
     "last_price_dollars": "0.04", "volume_fp": "12000.00", "volume_24h_fp": "10.00", "close_time": "2027-06-10T12:00:00Z"},
    {"ticker": "KXTW-ILLIQ", "market_type": "binary", "yes_sub_title": "tiny", "yes_bid_dollars": "0.30", "yes_ask_dollars": "0.32",
     "last_price_dollars": "0.31", "volume_fp": "50.00", "close_time": "2027-06-10T12:00:00Z"},
    {"ticker": "KXTW-SCALAR", "market_type": "scalar", "yes_bid_dollars": "0.5", "yes_ask_dollars": "0.5", "volume_fp": "99999", "close_time": "2027-06-10T12:00:00Z"}]},
    {"event_ticker": "KXSPORT", "series_ticker": "KXSPORT", "title": "Taiwan baseball sports final", "markets": [
    {"ticker": "KXSPORT-1", "market_type": "binary", "yes_sub_title": "x", "yes_bid_dollars": "0.5", "yes_ask_dollars": "0.52", "volume_fp": "99999", "close_time": "2027-03-01T00:00:00Z"}]}],
    "cursor": ""}
POLY = {"events": [{"title": "China x Taiwan", "slug": "china-invade-taiwan", "markets": [
    {"conditionId": "0xabc", "question": "Will China invade Taiwan by December 2027?", "outcomes": "[\"Yes\",\"No\"]", "outcomePrices": "[\"0.06\",\"0.94\"]",
     "volumeNum": 50000, "endDate": "2027-06-10T12:00:00Z", "closed": False, "active": True},
    {"conditionId": "0xdef", "question": "Will China invade Taiwan (closed)?", "outcomes": "[\"Yes\",\"No\"]", "outcomePrices": "[\"0.5\",\"0.5\"]", "volumeNum": 9e9, "endDate": "2027-06-10T12:00:00Z", "closed": True}]}]}


def sess(kalshi=KALSHI, poly=POLY):
    return FakeSession({"external-api.kalshi.com": FakeResp(kalshi), "gamma-api.polymarket.com": FakeResp(poly)})


def test_rare_event_probability_is_not_inflated():
    assert probability.shrink_logit(0.01, 0.02, 0.2, 0.002, 0.998) < 0.015      # linear→0,5 daria ≈0,21
    assert 0.8 < probability.shrink_logit(0.9, 0.5, 0.2, 0.03, 0.97) / 1 < 0.9
    assert probability.rescale_horizon(0.1, 365, 600 * 0 + 180) == pytest.approx(1 - 0.9 ** (180 / 365))
    assert probability.rescale_horizon(0.1, 365, 30) is None


def test_market_scan_matching_liquidity_window_and_history(data_dir):
    st = markets.run(sess(), sleep=lambda x: None, now=NOW)
    doc = storage.load("markets.json")
    w = doc["watch"]["taiwan_military_action"]
    ids = {m["market_id"]: m for m in w["matches"]}
    assert set(ids) == {"KXTW-27", "KXTW-ILLIQ", "0xabc"}                      # esportes, escalar e fechado ficam de fora
    assert ids["KXTW-27"]["liquid"] and ids["KXTW-27"]["probability"] == 0.04 and not ids["KXTW-ILLIQ"]["liquid"] and ids["0xabc"]["liquid"]
    assert len(doc["history"]) == 3 and st["errors"] == []
    markets.run(sess(), sleep=lambda x: None, now=NOW)
    assert len(storage.load("markets.json")["history"]) == 3                  # mesmo dia não duplica


def test_one_source_failing_does_not_break_the_other(data_dir):
    s = FakeSession({"external-api.kalshi.com": RuntimeError("down"), "gamma-api.polymarket.com": FakeResp(POLY)})
    st = markets.run(s, sleep=lambda x: None, now=NOW)
    assert st["errors"] and "kalshi" in st["errors"][0] and st["matched"] == 1


def test_reference_probability_excludes_illiquid_and_averages_sources(data_dir):
    markets.run(sess(), sleep=lambda x: None, now=NOW)
    p, refs = markets.reference_probability("taiwan_military_action", 365, NOW)
    assert {r["source"] for r in refs} == {"kalshi", "polymarket"} and "KXTW-ILLIQ" not in json.dumps(refs)
    assert p == pytest.approx((0.04 + 0.06) / 2, abs=0.002)
    assert markets.reference_probability("nuclear_weapon_use", 365, NOW) is None


def test_ai_forecast_for_watch_question_blends_market_and_sets_baseline(data_dir, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    seed_ai_world(); markets.run(sess(), sleep=lambda x: None, now=NOW)
    pr = proposal("China realiza ação militar contra Taiwan em 365 dias", ["CLU-a"], p=0.05)
    pr.update(horizon_days=365, watch_id="taiwan_military_action", rarity="rare", base_rate=0.5, base_rate_reasoning="x" * 10)
    st = forecaster.run(PostSession([gem({"forecasts": [pr], "revisions": [], "notes": ""})]), sleep=lambda x: None, now=NOW)
    f = next(x for x in storage.load("forecasts.json")["forecasts"] if x.get("watch_id"))
    p_sh = probability.shrink_logit(0.05, 0.02, 0.2, 0.002, 0.998)           # usa a taxa do watchlist (0,02), não a da IA
    assert f["base_rate"] == 0.02 and f["p_ai_shrunk"] == pytest.approx(p_sh, abs=1e-4)
    assert f["probability"] == pytest.approx(0.6 * 0.05 + 0.4 * p_sh, abs=0.003)
    assert f["baseline_probability"] == pytest.approx(0.05, abs=0.003) and len(f["market_refs"]) == 2
    assert "duas agências" in f["resolution_criteria"] and 0.002 <= f["probability"] < 0.1
    # mesma pergunta/horizonte não repete
    st2 = forecaster.run(PostSession([gem({"forecasts": [pr], "revisions": [], "notes": ""})]), sleep=lambda x: None, now=NOW)
    assert st2["ai_rejected"] == 1
    # mercado se move → revisão determinística, original intacto
    d = storage.load("markets.json")
    for m in d["watch"]["taiwan_military_action"]["matches"]:
        m["probability"] = 0.25
    storage.save("markets.json", d)
    st3 = forecaster.market_revisions(storage.load_config("settings.json"), NOW)
    rev = storage.load("revisions.json")["revisions"][-1]
    assert st3["market_revised"] == 1 and rev["new_evidence"][0]["type"] == "market_update" and rev["new_probability"] > f["probability"]
    assert next(x for x in storage.load("forecasts.json")["forecasts"] if x.get("watch_id"))["probability"] == f["probability"]


def test_rare_without_base_rate_or_bad_base_rate_rejected(data_dir, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k"); seed_ai_world()
    a = proposal("Evento raro hipotético sem taxa de referência informada", ["CLU-a"], p=0.01); a["rarity"] = "rare"
    b = proposal("Outro evento hipotético com taxa de referência absurda", ["CLU-b"], p=0.5); b.update(rarity="common", base_rate=0.99)
    st = forecaster.run(PostSession([gem({"forecasts": [a, b], "revisions": [], "notes": ""})]), sleep=lambda x: None, now=NOW)
    assert st["ai_rejected"] == 2 and st["ai_created"] == 0