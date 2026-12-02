"""Persistência JSON: escrita atômica, validação básica, backup e regra de imutabilidade."""
import json, os, shutil, tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("PSY_DATA_DIR", ROOT / "data"))
CONFIG_DIR = Path(os.environ.get("PSY_CONFIG_DIR", ROOT / "config"))
MAX_LOG_ENTRIES = 1000


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load(name):
    path = DATA_DIR / name
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or "schema_version" not in data:
        raise ValueError(f"{name}: JSON inválido (falta schema_version)")
    return data


def save(name, data):
    """Escrita atômica: grava em arquivo temporário e substitui."""
    if not isinstance(data, dict) or "schema_version" not in data:
        raise ValueError("Dados sem schema_version não podem ser salvos")
    path = DATA_DIR / name
    fd, tmp = tempfile.mkstemp(dir=DATA_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def backup(name):
    src = DATA_DIR / name
    dst_dir = DATA_DIR / "backups"
    dst_dir.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    shutil.copy2(src, dst_dir / f"{stamp}_{name}")


def add_forecast(forecast):
    """Cria previsão nova. Nunca sobrescreve um ID existente."""
    data = load("forecasts.json")
    if any(f["id"] == forecast["id"] for f in data["forecasts"]):
        raise ValueError(f"Previsão {forecast['id']} já existe e é imutável")
    data["forecasts"].append(forecast)
    save("forecasts.json", data)


def add_revision(forecast_id, new_probability, evidence, justification):
    """Registra revisão; a previsão original permanece intacta."""
    forecasts = load("forecasts.json")["forecasts"]
    original = next((f for f in forecasts if f["id"] == forecast_id), None)
    if original is None:
        raise KeyError(forecast_id)
    revs = load("revisions.json")
    previous = [r for r in revs["revisions"] if r["forecast_id"] == forecast_id]
    prev_p = previous[-1]["new_probability"] if previous else original["probability"]
    revs["revisions"].append({
        "forecast_id": forecast_id,
        "date": now_iso(),
        "previous_probability": prev_p,
        "new_probability": new_probability,
        "new_evidence": evidence,
        "justification": justification,
    })
    save("revisions.json", revs)


def load_config(name):
    with open(CONFIG_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def append_log(level, module, message, extra=None):
    """Log operacional (limitado a MAX_LOG_ENTRIES; não faz parte da memória científica)."""
    try:
        data = load("system_log.json")
    except FileNotFoundError:
        data = {"schema_version": 1, "entries": []}
    data["entries"].append({"time": now_iso(), "level": level, "module": module,
                            "message": str(message)[:500], "extra": extra or {}})
    data["entries"] = data["entries"][-MAX_LOG_ENTRIES:]
    save("system_log.json", data)
