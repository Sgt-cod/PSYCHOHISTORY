"""Rotina de análise e previsão. Uso: python -m engine.run_analysis"""
import json
import sys

from . import analyzer, forecaster, markets, storage


def main(argv):
    out = {}
    for name, fn in (("markets", markets.run), ("analysis", analyzer.run), ("forecasting", forecaster.run)):
        try:
            out[name] = fn()
        except Exception as e:  # nunca apagar dados: só registrar
            storage.append_log("ERROR", name, f"falha: {str(e)[:200]}")
            out[name + "_error"] = str(e)[:200]
    try:
        fc = storage.load("forecasts.json")["forecasts"]
        state = storage.load("world_state.json")
        state["active_forecasts"] = sum(f["status"] in ("active", "awaiting_evidence", "pending_review") for f in fc)
        state["closed_forecasts"] = sum(f["status"] in ("resolved", "inconclusive") for f in fc)
        state["last_analysis"] = storage.now_iso()
        storage.save("world_state.json", state)
    except Exception as e:
        out["state_error"] = str(e)[:200]
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))