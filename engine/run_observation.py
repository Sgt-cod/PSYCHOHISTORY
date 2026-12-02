"""Rotina de observação: coleta + processamento. Uso: python -m engine.run_observation [--collect-only|--process-only]"""
import json
import sys

from . import collector, processor, storage


def main(argv):
    out = {}
    if "--process-only" not in argv:
        try:
            out["collect"], report = collector.run()
            for r in report:
                line = ("OK   " if r["ok"] else "FAIL ") + r["source"] + (f" n={r['n']}" if r["ok"] else f" {r['error']}")
                if r.get("note"):
                    line += f"  [VAZIO: {r['note']}]"
                print(line)
        except Exception as e:  # nunca apagar dados: apenas registrar
            storage.append_log("ERROR", "collector", f"falha na coleta: {e}")
            out["collect_error"] = str(e)
    if "--collect-only" not in argv:
        try:
            out["process"] = processor.process()
        except Exception as e:
            storage.append_log("ERROR", "processor", f"falha no processamento: {e}")
            out["process_error"] = str(e)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
