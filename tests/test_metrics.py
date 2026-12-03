from engine import metrics as m


def rec(p, o, cat="economy", h=90, typ="ai_analysis", date="2026-01-01", base=None, method="resolved"):
    return {"probability_initial": p, "probability_final": p, "outcome": o, "category": cat, "horizon_days": h, "type": typ,
            "evaluated_at": date + "T00:00:00+00:00", "model_label": "m", "resolution_method": method,
            "baseline_probability": base, "result": "confirmed" if o else "not_confirmed"}


def test_brier_formula():
    assert abs(m.brier(0.8, 1) - 0.04) < 1e-12 and m.brier(0.3, 1) == 0.48999999999999994 or abs(m.brier(0.3, 1) - 0.49) < 1e-12


def test_summary_hit_rate_ignores_exactly_half():
    s = m.summarize([rec(0.8, 1), rec(0.2, 0), rec(0.7, 0), rec(0.5, 1)])
    assert s["n"] == 4 and s["n_hit_rate"] == 3 and abs(s["hit_rate"] - 2 / 3) < 1e-3
    assert m.summarize([])["brier_mean"] is None


def test_calibration_bins_and_reliability_flag():
    c = m.calibration([rec(0.85, 1), rec(0.82, 0), rec(0.1, 0), rec(1.0, 1)])
    by = {b["bin"]: b for b in c}
    assert by["0.8-0.9"]["n"] == 2 and by["0.8-0.9"]["observed_frequency"] == 0.5 and not by["0.8-0.9"]["reliable"]
    assert by["0.9-1.0"]["n"] == 1


def test_baselines_skill_scores():
    recs = [rec(0.9, 1, base=0.5), rec(0.1, 0, base=0.5)]
    b = m.baselines(recs)
    assert b["model_brier"] == 0.01 and b["neutral_0.5_brier"] == 0.25 and b["skill_vs_neutral"] == 0.96


def test_groups_and_horizon_buckets():
    g = m.group([rec(0.9, 1, cat="economy"), rec(0.9, 0, cat="society")], lambda r: r["category"])
    assert set(g) == {"economy", "society"}
    assert [m.horizon_bucket(h) for h in (30, 90, 180, 365, 900)] == ["30d", "90d", "6m", "1y", ">1y"]


def test_no_learning_claim_with_small_sample_and_history():
    evals = [dict(rec(0.8, 1, date="2026-01-0%d" % i), type="ai_analysis") for i in range(1, 4)]
    out = m.compute(evals, "t", min_n=30)
    assert out["learning_claim_allowed"] is False and "insuficiente" in out["evidence_statement"]
    assert out["calibration_review"]["status"] == "insufficient_data"
    assert out["history"][-1]["n"] == 3


def test_claims_allowed_with_enough_data():
    evals = [rec(0.7, i % 2, date=f"2026-01-{(i % 28) + 1:02d}") for i in range(40)]
    out = m.compute(evals, "t", min_n=30)
    assert out["learning_claim_allowed"] is True and "improvement" in out
    assert out["calibration_review"]["status"] == "available"