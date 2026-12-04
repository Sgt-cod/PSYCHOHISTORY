import gzip
import json
from datetime import datetime, timedelta, timezone
import pytest
from engine import maintenance, reports, run_maintenance, storage

NOW = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)


def fc(fid="FC-1", p=0.7):
    return {"id": fid, "type": "ai_analysis", "created_at": "2026-12-01T00:00:00+00:00", "description": "Descricao longa o bastante", "category": "economy",
            "probability": p, "horizon_days": 90, "verification_date": "2027-03-01", "resolution_criteria": "criterio", "status": "active"}


def put_fc(*fs):
    d = storage.load("forecasts.json"); d["forecasts"] = list(fs); storage.save("forecasts.json", d)


def test_integrity_detects_retroactive_edit_and_removal_but_allows_status_change(data_dir):
    put_fc(fc("FC-1"), fc("FC-2"))
    assert maintenance.check_integrity(NOW)["violations"] == [] 
    a, b = fc("FC-1"), fc("FC-2"); a["status"] = "resolved"                       # status é ciclo de vida: permitido
    put_fc(a, b)
    assert maintenance.check_integrity(NOW)["violations"] == []
    a["probability"] = 0.95                                                       # alteração retroativa: proibido
    put_fc(a)                                                                     # e FC-2 removida
    v = maintenance.check_integrity(NOW)["violations"]
    assert {x["forecast_id"] for x in v} == {"FC-1", "FC-2"}
    assert any(e["level"] == "ERROR" for e in storage.load("system_log.json")["entries"])


def test_ledger_never_rewrites_registered_fingerprint(data_dir):
    put_fc(fc("FC-1", 0.7)); maintenance.check_integrity(NOW)
    fp = storage.load("integrity.json")["registered"]["FC-1"]["fingerprint"]
    put_fc(fc("FC-1", 0.2)); maintenance.check_integrity(NOW)
    assert storage.load("integrity.json")["registered"]["FC-1"]["fingerprint"] == fp


def test_validate_json_files_flags_broken_and_missing_schema(data_dir):
    assert maintenance.validate_json_files() == []
    (data_dir / "broken.json").write_text("{nao e json")
    (data_dir / "noschema.json").write_text("{}")
    p = maintenance.validate_json_files()
    assert any("broken.json" in x for x in p) and any("noschema.json" in x for x in p)


def test_backup_respects_interval_and_prunes(data_dir):
    put_fc(fc()); 
    assert maintenance.backup(NOW).startswith("backup_20261206")
    assert maintenance.backup(NOW + timedelta(days=2)) is None
    for i in range(1, 12):
        maintenance.backup(NOW + timedelta(days=8 * i))
    assert len(list((data_dir / "backups").glob("backup_*.tar.gz"))) == maintenance.cfg()["keep_backups"]


def test_archive_moves_old_events_and_keeps_recent(data_dir):
    ev = lambda i, d: {"id": f"EVT-{i}", "title": "t", "domain": "x.com", "url": "https://x.com/1", "published_at": None, "collected_at": d, "summary": "", "category_hint": "economy"}
    d = storage.load("events.json"); d["events"] = [ev(1, "2026-06-01T00:00:00+00:00"), ev(2, "2026-12-01T00:00:00+00:00")]; storage.save("events.json", d)
    assert maintenance.archive_old_events(NOW) == 1
    assert [e["id"] for e in storage.load("events.json")["events"]] == ["EVT-2"]
    with gzip.open(data_dir / "historical_reports" / "events_2026-06.json.gz", "rt") as f:
        assert json.load(f)["events"][0]["id"] == "EVT-1"
    assert maintenance.archive_old_events(NOW) == 0


def test_export_site_trims_events_and_writes_manifest(data_dir, tmp_path):
    ev = lambda i, d: {"id": f"EVT-{i}", "title": "t", "domain": "x.com", "url": "https://x.com/1", "published_at": None, "collected_at": d, "summary": "SEGREDO-INTERNO", "category_hint": "economy"}
    d = storage.load("events.json"); d["events"] = [ev(1, "2026-01-01T00:00:00+00:00"), ev(2, "2026-12-01T00:00:00+00:00")]; storage.save("events.json", d)
    m = maintenance.export_site(tmp_path / "site", NOW)
    out = json.loads((tmp_path / "site" / "events.json").read_text())
    assert [e["id"] for e in out["events"]] == ["EVT-2"] and "summary" not in out["events"][0]
    assert not (tmp_path / "site" / "integrity.json").exists() and "generated_at" in m
    assert (tmp_path / "site" / "manifest.json").exists()


def test_reports_are_generated_indexed_and_neutralize_markup(data_dir):
    c = storage.load("clusters.json")
    c["clusters"] = [{"id": "CLU-1", "title": "[x](http://evil) <script>alert(1)</script>", "category": "economy", "relevance": 0.5, "n_domains": 2,
                      "evidence_level": "media_coverage", "first_collected": NOW.isoformat()}]
    storage.save("clusters.json", c)
    w, m = reports.weekly_report(NOW), reports.monthly_report(NOW)
    txt = (data_dir / "historical_reports" / w).read_text()
    assert "<script>" not in txt and "](http" not in txt and "cobertura jornalística, não confirmada" in txt
    assert "não declara precisão" in (data_dir / "historical_reports" / m).read_text()
    idx = storage.load("reports_index.json")["reports"]
    assert {r["kind"] for r in idx} == {"weekly", "monthly"}
    reports.weekly_report(NOW)
    assert len(storage.load("reports_index.json")["reports"]) == 2          # sem duplicar índice


def test_weekly_routine_sets_integrity_flag(data_dir, monkeypatch):
    put_fc(fc())
    out = run_maintenance.weekly()
    assert storage.load("world_state.json")["integrity_ok"] is True and out["integrity"]["violations"] == []
    a = fc(); a["probability"] = 0.1; put_fc(a)
    run_maintenance.weekly()
    assert storage.load("world_state.json")["integrity_ok"] is False