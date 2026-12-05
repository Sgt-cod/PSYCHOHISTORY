"""Modelos probabilísticos. Cada função tem finalidade e premissas explícitas.

Evento modelado: "o próximo valor anual de uma série será MENOR que o último observado".
Premissas: tendência linear local, resíduos independentes ~ simétricos, sem quebra estrutural.
"""
import math

import numpy as np


def clip(p, lo=0.03, hi=0.97):
    return float(min(hi, max(lo, p)))


def normal_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def shrink_toward_half(p, shrink):
    """Encolhe uma probabilidade de IA em direção a 0,5 (heurística de cautela; será calibrada na Etapa 7)."""
    return 0.5 + (1 - shrink) * (p - 0.5)


def logit(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def inv_logit(x):
    return 1 / (1 + math.exp(-x))


def shrink_logit(p, base, shrink, lo, hi):
    """Encolhe em escala logit rumo à TAXA DE REFERÊNCIA (não a 0,5): não infla eventos raros.
    Ex.: p=0,01 com base 0,02 → ≈0,0115 (o encolhimento linear a 0,5 daria ≈0,21)."""
    return clip(inv_logit((1 - shrink) * logit(p) + shrink * logit(base)), lo, hi)


def rescale_horizon(p, market_days, target_days):
    """Converte a probabilidade de um mercado com horizonte H para o horizonte h do nosso evento, assumindo risco
    (hazard) constante: p_h = 1-(1-p)^(h/H). Só vale para razões moderadas; retorna None fora de [0,25; 4]."""
    if market_days <= 0 or target_days <= 0:
        return None
    r = target_days / market_days
    if not 0.25 <= r <= 4:
        return None
    return 1 - (1 - min(max(p, 0.0), 0.999999)) ** r


def combine(p_trend, p_base, weight_trend):
    return clip(weight_trend * p_trend + (1 - weight_trend) * p_base)


def prob_next_below_last(xs, ys, n_sims=20000, seed=42):
    """Retorna dict com p_trend (analítico), p_mc (Monte Carlo por bootstrap de resíduos) e p_base
    (taxa histórica de quedas, suavizada por Laplace = baseline de referência)."""
    x = np.array(xs, float)
    y = np.array(ys, float)
    n = len(y)
    if n < 4:
        raise ValueError("pontos insuficientes")
    slope, intercept = np.polyfit(x, y, 1)
    resid = y - (intercept + slope * x)
    s = math.sqrt(float(np.sum(resid ** 2)) / (n - 2))
    x0 = x[-1] + 1
    pred = intercept + slope * x0
    sxx = float(np.sum((x - x.mean()) ** 2))
    sd_pred = s * math.sqrt(1 + 1 / n + (x0 - x.mean()) ** 2 / sxx)
    last = y[-1]
    if sd_pred > 0:
        p_trend = normal_cdf((last - pred) / sd_pred)
    else:
        p_trend = 1.0 if pred < last else 0.0
    rng = np.random.default_rng(seed)
    sims = pred + rng.choice(resid, size=n_sims, replace=True)
    p_mc = float(np.mean(sims < last))
    diffs = np.diff(y)
    p_base = float((np.sum(diffs < 0) + 1) / (len(diffs) + 2))
    return {"p_trend": float(p_trend), "p_mc": p_mc, "p_base": p_base, "predicted_next": float(pred),
            "sd_pred": float(sd_pred), "slope": float(slope), "n_points": n}