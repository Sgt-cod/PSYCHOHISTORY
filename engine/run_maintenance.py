"""Rotinas de manutenção. Uso:
  python -m engine.run_maintenance --weekly        (integridade, validação, backup, arquivamento, relatórios)
  python -m engine.run_maintenance --export DIR    (prepara os dados do painel em DIR)"""
import json
import sys
from datetime import datetime, timezone

from . import maintenance, reports, storage


def weekly():
    now = datetime.now(timezone.utc)
    out = {}
    steps = [("integrity", maintenance.check_integrity), ("json_problems", maintenance.validate_json_files),
             ("backup", maintenance.backup), ("archived_events", maintenance.archive_old_events),
             ("weekly_report", reports.weekly_report)]
    if now.day <= 7:
        steps.append(("monthly_report", reports.monthly_report))
    for name, fn in steps:
        try:
            out[name] = fn()
        except Exception as e:  # uma falha não impede as demais rotinas
            storage.append_log("ERROR", "maintenance", f"{name} falhou: {str(e)[:200]}")
            out[name + "_error"] = str(e)[:200]
    try:
        st = storage.load("world_state.json")
        st["integrity_ok"] = not out.get("integrity", {}).get("violations") and "integrity_error" not in out
        st["last_maintenance"] = storage.now_iso()
        storage.save("world_state.json", st)
    except Exception as e:
        out["state_error"] = str(e)[:200]
    return out


def main(argv):
    if "--export" in argv:
        print(json.dumps(maintenance.export_site(argv[argv.index("--export") + 1]), indent=2))
        return 0
    print(json.dumps(weekly(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))