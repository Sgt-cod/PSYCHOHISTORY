"""Uso (workflow Manual Event): EVENT_TEXT e HORIZON_DAYS vêm de variáveis de ambiente (nunca interpolados no shell)."""
import json
import os
import sys

from . import manual_event, storage


def main():
    try:
        rec = manual_event.run(os.environ.get("EVENT_TEXT", ""), os.environ.get("HORIZON_DAYS", "365") or "365")
    except Exception as e:  # nada é apagado; só registrar
        storage.append_log("ERROR", "manual_event", f"falha: {str(e)[:200]}")
        rec = {"status": "error", "reason": str(e)[:200]}
    out = {k: rec.get(k) for k in ("id", "status", "probability", "forecast_id", "reason", "interpretation", "market_errors") if rec.get(k) is not None}
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())