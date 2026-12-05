"""MAINTENANCE — integridade (anti-alteração retroativa), validação de JSON, backups, arquivamento e exportação do painel.
Somente biblioteca padrão (o deploy do painel não precisa instalar dependências)."""
import gzip
import hashlib
import io
import json
import shutil
import tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import storage

MODULE = "maintenance"
IMMUTABLE = ("id", "type", "created_at", "description", "category", "probability", "horizon_days",
             "verification_date", "resolution_criteria")
CRITICAL = ["forecasts.json", "revisions.json", "evaluations.json", "accuracy.json", "scenarios.json",
            "analyses.json", "integrity.json", "world_state.json"]
SITE_FILES = ["world_state", "indicators", "clusters", "analyses", "forecasts", "revisions", "evaluations", "accuracy",
              "scenarios", "system_log", "reports_index", "markets", "manual_requests"]
DEFAULTS = {"backup_every_days": 7, "keep_backups": 8, "archive_events_after_days": 120, "site_event_days": 90}


def cfg():
    try:
        return {**DEFAULTS, **storage.load_config("settings.json").get("maintenance", {})}
    except FileNotFoundError:
        return dict(DEFAULTS)


def _load_or(name, default):
    try:
        return storage.load(name)
    except FileNotFoundError:
        return default


def fingerprint(f):
    blob = json.dumps({k: f.get(k) for k in IMMUTABLE}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def check_integrity(now=None):
    """Livro-razão append-only: registra o hash dos campos imutáveis de cada previsão; qualquer mudança ou
    remoção posterior é uma violação. O livro-razão nunca atualiza hashes já registrados."""
    now = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    ledger = _load_or("integrity.json", {"schema_version": 1, "registered": {}})
    forecasts = storage.load("forecasts.json")["forecasts"]
    violations, new = [], 0
    present = set()
    for f in forecasts:
        present.add(f["id"])
        fp = fingerprint(f)
        if f["id"] not in ledger["registered"]:
            ledger["registered"][f["id"]] = {"fingerprint": fp, "registered_at": now}
            new += 1
        elif ledger["registered"][f["id"]]["fingerprint"] != fp:
            violations.append({"forecast_id": f["id"], "detail": "campos imutáveis alterados após o registro"})
    for fid in ledger["registered"]:
        if fid not in present:
            violations.append({"forecast_id": fid, "detail": "previsão registrada foi removida"})
    storage.save("integrity.json", ledger)
    if violations:
        storage.append_log("ERROR", MODULE, "VIOLAÇÃO DE INTEGRIDADE", {"violations": violations[:10]})
    return {"registered_new": new, "total": len(ledger["registered"]), "violations": violations}


def validate_json_files():
    problems = []
    for p in sorted(storage.DATA_DIR.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(d, dict) or "schema_version" not in d:
                problems.append(f"{p.name}: sem schema_version")
        except ValueError as e:
            problems.append(f"{p.name}: JSON inválido ({str(e)[:60]})")
    if problems:
        storage.append_log("ERROR", MODULE, "arquivos JSON com problema", {"problems": problems[:10]})
    return problems


def backup(now=None):
    now = now or datetime.now(timezone.utc)
    c = cfg()
    d = storage.DATA_DIR / "backups"
    d.mkdir(exist_ok=True)
    existing = sorted(d.glob("backup_*.tar.gz"))
    if existing:
        last = datetime.strptime(existing[-1].name[7:15], "%Y%m%d").replace(tzinfo=timezone.utc)
        if now - last < timedelta(days=c["backup_every_days"]):
            return None
    path = d / f"backup_{now.strftime('%Y%m%d')}.tar.gz"
    with tarfile.open(path, "w:gz") as tar:
        for name in CRITICAL:
            if (storage.DATA_DIR / name).exists():
                tar.add(storage.DATA_DIR / name, arcname=name)
    for old in sorted(d.glob("backup_*.tar.gz"))[:-c["keep_backups"]]:
        old.unlink()
    storage.append_log("INFO", MODULE, f"backup criado: {path.name}")
    return path.name


def archive_old_events(now=None):
    """Move eventos antigos (> N dias; maior que a janela do processador) para arquivos mensais .json.gz."""
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=cfg()["archive_events_after_days"])).isoformat()
    doc = storage.load("events.json")
    old = [e for e in doc["events"] if e["collected_at"] < cutoff]
    if not old:
        return 0
    arch = storage.DATA_DIR / "historical_reports"
    arch.mkdir(exist_ok=True)
    by_month = {}
    for e in old:
        by_month.setdefault(e["collected_at"][:7], []).append(e)
    for month, evs in by_month.items():
        p = arch / f"events_{month}.json.gz"
        cur = []
        if p.exists():
            with gzip.open(p, "rt", encoding="utf-8") as f:
                cur = json.load(f)["events"]
        ids = {e["id"] for e in cur}
        merged = cur + [e for e in evs if e["id"] not in ids]
        with gzip.open(p, "wt", encoding="utf-8") as f:
            json.dump({"schema_version": 1, "events": merged}, f, ensure_ascii=False)
        with gzip.open(p, "rt", encoding="utf-8") as f:           # verifica leitura antes de remover do arquivo vivo
            assert len(json.load(f)["events"]) == len(merged)
    keep = [e for e in doc["events"] if e["collected_at"] >= cutoff]
    doc["events"] = keep
    storage.save("events.json", doc)
    storage.append_log("INFO", MODULE, f"{len(old)} eventos arquivados")
    return len(old)


def export_site(outdir, now=None):
    """Copia para o painel só o necessário; eventos em forma enxuta (últimos N dias)."""
    now = now or datetime.now(timezone.utc)
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    sizes = {}
    for name in SITE_FILES:
        src = storage.DATA_DIR / f"{name}.json"
        if src.exists():
            shutil.copy2(src, out / src.name)
            sizes[src.name] = src.stat().st_size
    ev_path = storage.DATA_DIR / "events.json"
    if ev_path.exists():
        cut = (now - timedelta(days=cfg()["site_event_days"])).isoformat()
        evs = [{k: e.get(k) for k in ("id", "title", "domain", "url", "published_at", "collected_at", "category_hint")}
               for e in storage.load("events.json")["events"] if e["collected_at"] >= cut]
        (out / "events.json").write_text(json.dumps({"schema_version": 1, "events": evs}, ensure_ascii=False), encoding="utf-8")
        sizes["events.json"] = (out / "events.json").stat().st_size
    rep = storage.DATA_DIR / "historical_reports"
    if rep.exists():
        (out / "historical_reports").mkdir(exist_ok=True)
        for p in rep.glob("*.md"):
            shutil.copy2(p, out / "historical_reports" / p.name)
    manifest = {"schema_version": 1, "generated_at": now.isoformat(timespec="seconds"), "files": sizes}
    (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return manifest