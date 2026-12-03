"""Métricas de precisão probabilística. Funções puras e auditáveis."""
import numpy as np

BINS = [(i / 10, (i + 1) / 10) for i in range(10)]


def brier(p, o):
    return (p - o) ** 2


def scored(evals):
    return [e for e in evals if e["outcome"] in (0, 1)]


def summarize(recs, key="probability_initial"):
    if not recs:
        return {"n": 0, "brier_mean": None, "hit_rate": None, "n_hit_rate": 0}
    br = float(np.mean([brier(r[key], r["outcome"]) for r in recs]))
    dec = [r for r in recs if r[key] != 0.5]  # p=0,5 não prevê lado algum
    hit = float(np.mean([(r[key] > 0.5) == (r["outcome"] == 1) for r in dec])) if dec else None
    return {"n": len(recs), "brier_mean": round(br, 4), "hit_rate": None if hit is None else round(hit, 4),
            "n_hit_rate": len(dec)}


def group(recs, keyfn):
    buckets = {}
    for r in recs:
        buckets.setdefault(keyfn(r), []).append(r)
    return {k: summarize(v) for k, v in sorted(buckets.items())}


def horizon_bucket(h):
    return "30d" if h <= 45 else "90d" if h <= 120 else "6m" if h <= 240 else "1y" if h <= 400 else ">1y"


def calibration(recs, key="probability_initial"):
    out = []
    for i, (lo, hi) in enumerate(BINS):
        m = [r for r in recs if lo <= r[key] < hi or (i == 9 and r[key] == 1.0)]
        if m:
            out.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": len(m), "mean_predicted": round(float(np.mean([r[key] for r in m])), 4),
                        "observed_frequency": round(float(np.mean([r["outcome"] for r in m])), 4), "reliable": len(m) >= 5})
    return out


def baselines(recs):
    """Compara o modelo com: (a) palpite neutro 0,5; (b) baseline armazenado (taxa histórica) quando existe."""
    if not recs:
        return {"n": 0}
    model = float(np.mean([brier(r["probability_initial"], r["outcome"]) for r in recs]))
    b05 = float(np.mean([brier(0.5, r["outcome"]) for r in recs]))
    bst = float(np.mean([brier(r["baseline_probability"] if r.get("baseline_probability") is not None else 0.5, r["outcome"])
                         for r in recs]))
    skill = lambda b: None if b == 0 else round(1 - model / b, 4)
    return {"n": len(recs), "model_brier": round(model, 4), "neutral_0.5_brier": round(b05, 4),
            "stored_baseline_brier": round(bst, 4), "skill_vs_neutral": skill(b05), "skill_vs_stored_baseline": skill(bst)}


def history(recs):
    out, cum = [], []
    for r in sorted(recs, key=lambda x: x["evaluated_at"]):
        cum.append(brier(r["probability_initial"], r["outcome"]))
        out.append({"date": r["evaluated_at"][:10], "n": len(cum), "brier_mean": round(float(np.mean(cum)), 4)})
    last = {}
    for h in out:
        last[h["date"]] = h
    return list(last.values())


def calibration_review(recs, min_n):
    """Só relata (não altera nada). Inclinação < 1 sugere excesso de confiança."""
    ai = [r for r in recs if r["type"] == "ai_analysis"]
    if len(ai) < min_n:
        return {"status": "insufficient_data", "n": len(ai), "min_n": min_n}
    p, o = np.array([r["probability_initial"] for r in ai]), np.array([r["outcome"] for r in ai], float)
    slope = float(np.polyfit(p, o, 1)[0]) if p.std() > 0 else None
    sug = None if slope is None else round(min(0.6, max(0.0, 1 - slope)), 2)
    return {"status": "available", "n": len(ai), "calibration_slope": None if slope is None else round(slope, 3),
            "suggested_ai_shrinkage": sug, "note": "Apenas sugestão; aplique manualmente em config/settings.json."}


def compute(evals, now_iso, min_n=30):
    sc = scored(evals)
    out = {"schema_version": 1, "generated_at": now_iso, "n_evaluated": len(evals), "n_scored": len(sc),
           "n_inconclusive": sum(e["result"] == "inconclusive" for e in evals),
           "n_partial": sum(e["result"] == "partial" for e in evals),
           "overall": summarize(sc), "overall_final_probability": summarize(sc, "probability_final"),
           "by_category": group(sc, lambda r: r["category"]), "by_horizon": group(sc, lambda r: horizon_bucket(r["horizon_days"])),
           "by_type": group(sc, lambda r: r["type"]), "by_model": group(sc, lambda r: r["model_label"]),
           "by_resolution_method": group(sc, lambda r: r["resolution_method"]),
           "calibration": calibration(sc), "baselines": baselines(sc), "history": history(sc),
           "calibration_review": calibration_review(sc, min_n)}
    if len(sc) < min_n:
        out["evidence_statement"] = (f"Amostra insuficiente (n={len(sc)} < {min_n}): não há base estatística para afirmar "
                                     "precisão, calibração ou aprendizado do sistema.")
        out["learning_claim_allowed"] = False
    else:
        ordered = sorted(sc, key=lambda r: r["evaluated_at"])
        h = len(ordered) // 2
        b1, b2 = summarize(ordered[:h])["brier_mean"], summarize(ordered[h:])["brier_mean"]
        out["improvement"] = {"first_half_brier": b1, "second_half_brier": b2, "delta": round(b2 - b1, 4)}
        out["evidence_statement"] = "Comparação descritiva entre metades; sem teste de significância estatística."
        out["learning_claim_allowed"] = True
    return out