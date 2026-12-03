"""Rotina de avaliação e cenários. Uso: python -m engine.run_evaluation [--evaluate-only|--scenarios-only]"""
import json
import sys

from . import evaluator, scenarios, storage


def main(argv):
    out = {}
    steps = []
    if "--scenarios-only" not in argv:
        steps.append(("evaluation", evaluator.run))
    if "--evaluate-only" not in argv:
        steps.append(("scenarios", scenarios.run))
    for name, fn in steps:
        try:
            out[name] = fn()
        except Exception as e:  # nunca apagar dados
            storage.append_log("ERROR", name, f"falha: {str(e)[:200]}")
            out[name + "_error"] = str(e)[:200]
    try:
        fc = storage.load("forecasts.json")["forecasts"]
        st = storage.load("world_state.json")
        st["active_forecasts"] = sum(f["status"] in ("active", "awaiting_evidence", "pending_review") for f in fc)
        st["closed_forecasts"] = sum(f["status"] in ("resolved", "inconclusive") for f in fc)
        st["last_evaluation"] = storage.now_iso()
        storage.save("world_state.json", st)
    except Exception as e:
        out["state_error"] = str(e)[:200]
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))