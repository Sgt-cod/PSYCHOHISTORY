import json
import shutil
from datetime import datetime, timezone
import pytest
from engine import evaluator, storage
from tests.conftest import FakeResp, FakeSession
from tests.test_analysis import PostSession, gem, Resp

NOW = datetime(2027, 3, 1, 12, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def cfg_dir(tmp_path, monkeypatch):
    d = tmp_path / "config"
    shutil.copytree(storage.CONFIG_DIR, d)
    monkeypatch.setattr(storage, "CONFIG_DIR", d)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    return d


def forecast(fid, ftype="indicator_model", ver="2027-01-31", p=0.7, **kw):
    f = {"id": fid, "type": ftype, "created_at": "2026-12-01T00:00:00+00:00", "description": "Indice X superara limiar Z",
         "category": "economy", "probability": p, "horizon_days": 60, "verification_date": ver, "status": "active",
         "resolution_criteria": "Indice X publicado pelo orgao Y superar limiar Z ate a data", "indicators": ["X"],
         "method": "indicator_model v1: regressao", "baseline_probability": 0.55}
    if ftype == "indicator_model":
        f["reference"] = {"indicator": "NY.GDP.MKTP.KD.ZG", "country": "WLD", "year": 2025, "value": 2.5}
    f.update(kw)
    return f


def put(*fs):
    d = storage.load("forecasts.json"); d["forecasts"] = list(fs); storage.save("forecasts.json", d)


def wb(value):
    return FakeSession({"worldbank": FakeResp([{"page": 1}, [{"date": "2026", "value": value}] if value is not None else None])})


def test_indicator_resolved_via_worldbank_with_brier(data_dir):
    put(forecast("FC-1", p=0.7))
    st = evaluator.run(wb(1.9), now=NOW)
    ev = storage.load("evaluations.json")["evaluations"][0]
    assert ev["result"] == "confirmed" and ev["outcome"] == 1 and ev["resolution_method"] == "worldbank_api"
    assert abs(ev["brier_initial"] - 0.09) < 1e-9 and ev["evidence"][0]["source"] == "World Bank API"
    f = storage.load("forecasts.json")["forecasts"][0]
    assert f["status"] == "resolved" and f["probability"] == 0.7        # conteúdo intocado
    assert storage.load("accuracy.json")["n_scored"] == 1 and st["resolved"] == 1
    evaluator.run(wb(1.9), now=NOW)
    assert len(storage.load("evaluations.json")["evaluations"]) == 1   # não reavalia


def test_not_confirmed_and_final_probability_uses_revision(data_dir):
    put(forecast("FC-1", p=0.7))
    r = storage.load("revisions.json")
    r["revisions"].append({"forecast_id": "FC-1", "date": "2027-01-10T00:00:00+00:00", "previous_probability": 0.7,
                           "new_probability": 0.4, "new_evidence": [], "justification": "x"})
    storage.save("revisions.json", r)
    evaluator.run(wb(3.0), now=NOW)
    ev = storage.load("evaluations.json")["evaluations"][0]
    assert ev["outcome"] == 0 and ev["probability_final"] == 0.4 and ev["brier_final"] < ev["brier_initial"]


def test_not_yet_published_waits_then_inconclusive_after_grace(data_dir):
    put(forecast("FC-1"))
    st = evaluator.run(wb(None), now=NOW)
    assert st["awaiting"] == 1 and storage.load("forecasts.json")["forecasts"][0]["status"] == "awaiting_evidence"
    late = datetime(2028, 6, 1, tzinfo=timezone.utc)
    evaluator.run(wb(None), now=late)
    ev = storage.load("evaluations.json")["evaluations"][0]
    assert ev["result"] == "inconclusive" and ev["outcome"] is None
    assert storage.load("accuracy.json")["n_scored"] == 0 and storage.load("accuracy.json")["n_inconclusive"] == 1


def test_not_due_forecast_untouched(data_dir):
    put(forecast("FC-1", ver="2027-12-31"))
    evaluator.run(wb(1.0), now=NOW)
    assert storage.load("evaluations.json")["evaluations"] == []


def seed_events():
    e = storage.load("events.json")
    e["events"] = [{"id": f"EVT-{i}", "title": "Indice X superou limiar Z segundo orgao Y", "summary": "", "domain": d,
                    "url": f"https://{d}/{i}", "published_at": "2027-01-20", "collected_at": "2027-01-20T00:00:00+00:00"}
                   for i, d in (("a", "one.com"), ("b", "two.com"), ("c", "one.com"))]
    storage.save("events.json", e)


def ai_forecast():
    return forecast("FC-AI", ftype="ai_analysis", method="ai_analysis v1 (gemini-x); encolhida", p=0.6)


def verdict(ids, outcome="yes"):
    return gem({"outcome": outcome, "justification": "Duas fontes distintas confirmam diretamente o criterio.", "evidence_event_ids": ids})


def test_ai_resolution_accepted_with_two_independent_domains(data_dir):
    put(ai_forecast()); seed_events()
    evaluator.run(PostSession([verdict(["EVT-a", "EVT-b"])]), sleep=lambda x: None, now=NOW)
    ev = storage.load("evaluations.json")["evaluations"][0]
    assert ev["resolution_method"] == "ai_proposed_independent_evidence" and ev["outcome"] == 1
    assert {e["domain"] for e in ev["evidence"]} == {"one.com", "two.com"}


def test_ai_resolution_single_domain_goes_to_pending_review_then_manual(data_dir, cfg_dir):
    put(ai_forecast()); seed_events()
    evaluator.run(PostSession([verdict(["EVT-a", "EVT-c"])]), sleep=lambda x: None, now=NOW)
    assert storage.load("forecasts.json")["forecasts"][0]["status"] == "pending_review"
    assert "FC-AI" in storage.load("evaluations.json")["pending"] and storage.load("evaluations.json")["evaluations"] == []
    (cfg_dir / "manual_resolutions.json").write_text(json.dumps({"schema_version": 1, "resolutions": {
        "FC-AI": {"outcome": "no", "source_url": "https://orgao.gov/dado", "note": "conferido"}}}))
    evaluator.run(PostSession([verdict([])]), sleep=lambda x: None, now=NOW)
    ev = storage.load("evaluations.json")["evaluations"][0]
    assert ev["resolution_method"] == "manual" and ev["outcome"] == 0 and "FC-AI" not in storage.load("evaluations.json")["pending"]


def test_manual_yes_without_source_is_ignored(data_dir, cfg_dir):
    put(forecast("FC-1")); 
    (cfg_dir / "manual_resolutions.json").write_text(json.dumps({"schema_version": 1, "resolutions": {"FC-1": {"outcome": "yes"}}}))
    evaluator.run(wb(None), now=NOW)
    assert storage.load("evaluations.json")["evaluations"] == []


def test_ai_invented_ids_do_not_count_and_ai_down_is_safe(data_dir):
    put(ai_forecast()); seed_events()
    evaluator.run(PostSession([verdict(["EVT-FAKE", "EVT-a"])]), sleep=lambda x: None, now=NOW)
    assert storage.load("forecasts.json")["forecasts"][0]["status"] == "pending_review"   # só 1 domínio válido
    put(ai_forecast())
    e = storage.load("evaluations.json"); e["pending"] = {}; storage.save("evaluations.json", e)
    st = evaluator.run(PostSession([Resp(500, {"error": {"message": "x"}})]), sleep=lambda x: None, now=NOW)
    assert st["errors"] >= 1 and storage.load("evaluations.json")["evaluations"] == []