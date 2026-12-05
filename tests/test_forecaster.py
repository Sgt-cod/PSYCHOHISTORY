import json
from datetime import datetime, timezone
import pytest
from engine import forecaster, storage
from tests.test_analysis import PostSession, gem, cluster, NOW


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")


def seed_indicator(last_value=2.0):
    ys = [4.0 - 0.15 * i + (0.1 if i % 2 else -0.1) for i in range(13)] + [last_value]
    pts = [{"date": str(2012 + i), "value": v} for i, v in enumerate(ys)]
    d = storage.load("indicators.json")
    d["series"]["NY.GDP.MKTP.KD.ZG"] = {"label": "Crescimento do PIB", "countries": {"WLD": pts}, "revisions_log": []}
    storage.save("indicators.json", d)


def test_indicator_forecast_created_once_and_complete(data_dir):
    seed_indicator()
    st = {"indicator_created": 1, "indicator_revised": 0}
    assert forecaster.run(now=NOW) == {**st, "market_revised": 0, "ai_round": "skipped"}
    assert forecaster.run(now=NOW)["indicator_created"] == 0            # idempotente
    f = storage.load("forecasts.json")["forecasts"]
    assert len(f) == 1 and f[0]["status"] == "active" and 0.03 <= f[0]["probability"] <= 0.97
    for k in ("evidence", "sources", "assumptions", "invalidating_factors", "alternative_scenarios", "method",
              "data_quality", "resolution_criteria", "verification_date", "baseline_probability"):
        assert f[0][k], k
    assert "estritamente menor" in f[0]["resolution_criteria"]
    assert datetime.fromisoformat(f[0]["verification_date"] + "T00:00:00+00:00") > NOW


def test_indicator_revision_keeps_original(data_dir):
    seed_indicator(2.0)
    forecaster.run(now=NOW)
    orig = storage.load("forecasts.json")["forecasts"][0]["probability"]
    seed_indicator(-5.0)                                                 # dado revisado (mesmo ano)
    forecaster.run(now=NOW)
    revs = storage.load("revisions.json")["revisions"]
    assert len(revs) == 1 and revs[0]["previous_probability"] == orig
    assert storage.load("forecasts.json")["forecasts"][0]["probability"] == orig


def seed_ai_world():
    c = storage.load("clusters.json"); c["clusters"] = [cluster("a"), cluster("b")]; storage.save("clusters.json", c)
    e = storage.load("events.json")
    e["events"] = [{"id": f"EVT-{i}", "title": f"T{i}", "url": f"https://x.com/{i}", "domain": "x.com"} for i in "ab"]
    storage.save("events.json", e)
    storage.save("analyses.json", {"schema_version": 1, "analyses": [{
        "id": "AN-2026-06-10-economy", "date": "2026-06-10", "dimension": "economy", "status": "ok",
        "summary": "s", "emerging_trends": [], "instability_factors": [], "insufficient_evidence": False,
        "relevant_events": [{"cluster_id": "CLU-a", "why_relevant": "x"}], "input_cluster_ids": ["CLU-a", "CLU-b"]}]})


def proposal(desc, ids, p=0.9):
    return {"description": desc, "category": "economy", "probability": p, "horizon_days": 90,
            "resolution_criteria": "Resolve SIM se o indicador X publicado pelo órgão Y superar Z até a data.",
            "resolution_source": "Órgão Y", "indicators": ["X"], "evidence_cluster_ids": ids,
            "assumptions": ["a"], "invalidating_factors": ["f"], "alternative_scenarios": ["s"],
            "analysis_confidence": "medium", "data_quality": "medium"}


def test_ai_round_validates_shrinks_and_rejects(data_dir, key):
    seed_ai_world()
    out = {"forecasts": [proposal("O índice X publicado pelo órgão Y superará o limiar Z em 90 dias", ["CLU-a"]),
                         proposal("Previsão com evidência inventada sobre outro tema totalmente diferente", ["CLU-FAKE"]),
                         proposal("O índice X publicado pelo órgão Y superará o limiar Z em 90 dias", ["CLU-b"])],
           "revisions": [], "notes": ""}
    st = forecaster.run(PostSession([gem(out)]), sleep=lambda x: None, now=NOW)
    assert st["ai_created"] == 1 and st["ai_rejected"] == 2
    f = storage.load("forecasts.json")["forecasts"][0]
    assert f["type"] == "ai_analysis" and f["p_ai_raw"] == 0.9 and abs(f["probability"] - 0.8529) < 1e-3
    assert f["evidence"][0]["cluster_id"] == "CLU-a" and f["sources"][0]["url"] == "https://x.com/a"
    assert f["analysis_confidence"] == "medium"   # confiança separada da probabilidade


def test_ai_revision_appended_original_untouched(data_dir, key):
    seed_ai_world()
    first = {"forecasts": [proposal("O índice X publicado pelo órgão Y superará o limiar Z em 90 dias", ["CLU-a"])],
             "revisions": [], "notes": ""}
    forecaster.run(PostSession([gem(first)]), sleep=lambda x: None, now=NOW)
    fid = storage.load("forecasts.json")["forecasts"][0]["id"]
    second = {"forecasts": [], "notes": "", "revisions": [
        {"forecast_id": fid, "new_probability": 0.4, "evidence_cluster_ids": ["CLU-b"],
         "justification": "Novo dado indica desaceleração relevante no indicador."},
        {"forecast_id": "FC-INEXISTENTE", "new_probability": 0.1, "evidence_cluster_ids": ["CLU-b"],
         "justification": "Justificativa longa o bastante para passar na regra."}]}
    st = forecaster.run(PostSession([gem(second)]), sleep=lambda x: None, now=NOW)
    assert st["ai_revised"] == 1 and st["ai_rejected"] == 1
    revs = storage.load("revisions.json")["revisions"]
    assert abs(revs[0]["previous_probability"] - 0.8529) < 1e-3 and abs(revs[0]["new_probability"] - 0.42) < 2e-3
    assert abs(storage.load("forecasts.json")["forecasts"][0]["probability"] - 0.8529) < 1e-3


def test_ai_failure_does_not_break_indicator_forecasts(data_dir, key):
    seed_ai_world(); seed_indicator()
    st = forecaster.run(PostSession([__import__("tests.test_analysis", fromlist=["Resp"]).Resp(500, {"error": {"message": "x"}})]),
                        sleep=lambda x: None, now=NOW)
    assert st["ai_round"] == "failed" and st["indicator_created"] == 1