import pytest
from datetime import datetime, timezone
from engine import scenarios, storage
from tests.test_analysis import PostSession, gem

NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)


def seed(data_dir, n=20):
    d = storage.load("indicators.json")
    pts = lambda f: [{"date": str(2006 + i), "value": f(i)} for i in range(n)]
    d["series"] = {"NY.GDP.MKTP.KD.ZG": {"label": "g", "countries": {"WLD": pts(lambda i: 3.0 + (0.5 if i % 2 else -0.5))}, "revisions_log": []},
                   "SP.POP.GROW": {"label": "pg", "countries": {"WLD": pts(lambda i: 1.4 - 0.03 * i)}, "revisions_log": []},
                   "SP.POP.TOTL": {"label": "p", "countries": {"WLD": pts(lambda i: 6.6e9 + 8e7 * i)}, "revisions_log": []}}
    storage.save("indicators.json", d)


def test_gdp_scenarios_are_ordered_and_sensitivity_monotonic(data_dir):
    seed(data_dir)
    a = scenarios.build_anchors(storage.load("indicators.json"), storage.load_config("evaluation.json")["scenarios"])
    g = {k: a["scenarios"][k]["gdp_index"]["by_year"]["2050"]["median"] for k in scenarios.IDS}
    assert g["acceleration"] > g["continuity"] > g["rupture"]
    assert 150 < g["continuity"] < 400                                   # ~3%/ano por 25 anos ≈ 2,1x
    pts = [p["gdp_index"] for p in a["sensitivity"]["points"]]
    assert pts == sorted(pts)
    y = a["scenarios"]["continuity"]["gdp_index"]["by_year"]
    assert y["2030"]["p10"] <= y["2030"]["median"] <= y["2030"]["p90"] and y["2030"]["median"] < y["2050"]["median"]
    p = a["scenarios"]["continuity"]["population"]["by_year"]
    assert 7.0 < p["2030"]["median"] < 9.5 and p["2030"]["median"] < p["2050"]["median"]


def test_insufficient_data_returns_none(data_dir):
    assert scenarios.build_anchors(storage.load("indicators.json"), storage.load_config("evaluation.json")["scenarios"]) is None


def narrative(ids=("continuity", "acceleration", "rupture"), years=(2030, 2040, 2050)):
    return {"caveats": ["c"], "scenarios": [{"id": i, "name": i, "premises": ["p"], "key_variables": ["k"], "triggers": ["t"],
            "breakpoints": ["b"], "altering_factors": ["a"], "consequences": [{"year": y, "items": ["x"]} for y in years],
            "plausibility": "medium", "plausibility_rationale": "r"} for i in ids]}


def deps():
    e = lambda a, b: {"from": a, "to": b, "direction": "negative", "strength": "medium", "time_lag": "long", "mechanism": "m"}
    return {"caveats": [], "edges": [e("public_debt", "economic_growth"), e("public_debt", "economic_growth"),
                                    e("inflation", "inflation"), e("ai_adoption", "automation_of_work")]}


def test_full_run_dedupes_edges_marks_hypothesis_and_respects_interval(data_dir, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k"); seed(data_dir)
    out = scenarios.run(PostSession([gem(narrative()), gem(deps())]), sleep=lambda x: None, now=NOW)
    assert out["status"] == "ok" and out["edges"] == 2
    r = storage.load("scenarios.json")["runs"][0]
    assert all(e["status"] == "hypothesis" for e in r["dependency_map"]["edges"]) and "Não são previsões" in r["disclaimer"]
    again = scenarios.run(PostSession([gem(narrative())]), sleep=lambda x: None, now=NOW)
    assert again["status"] == "skipped" and len(storage.load("scenarios.json")["runs"]) == 1


def test_incomplete_ai_scenarios_degrade_but_keep_anchors(data_dir, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k"); seed(data_dir)
    out = scenarios.run(PostSession([gem(narrative(years=(2030, 2040)))]), sleep=lambda x: None, now=NOW)
    r = storage.load("scenarios.json")["runs"][0]
    assert out["status"] == "degraded" and r["scenarios"] is None and r["anchors"] is not None


def test_no_key_degraded_mode(data_dir, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False); seed(data_dir)
    out = scenarios.run(None, sleep=lambda x: None, now=NOW)
    assert out["status"] == "degraded" and out["has_anchors"] is True