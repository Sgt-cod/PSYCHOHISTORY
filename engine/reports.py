"""Relatórios semanais e mensais determinísticos (sem IA): só apresentam dados já registrados."""
import re
from datetime import datetime, timedelta, timezone

from . import storage
from .maintenance import _load_or

LABELS = {"economy": "Economia global", "geopolitics": "Geopolítica", "technology": "Tecnologia e IA", "demography": "Demografia e migração",
          "environment": "Meio ambiente e energia", "society": "Sociedade e instituições"}


def _c(text, n=200):
    """Neutraliza markdown/HTML em texto externo."""
    return re.sub(r"[\[\]()<>`*_#|]", " ", re.sub(r"\s+", " ", str(text or ""))).strip()[:n]


def _since(items, key, cut):
    return [i for i in items if (i.get(key) or "") >= cut]


def _register(kind, period, path, now):
    idx = _load_or("reports_index.json", {"schema_version": 1, "reports": []})
    idx["reports"] = [r for r in idx["reports"] if not (r["kind"] == kind and r["period"] == period)]
    idx["reports"].append({"id": f"{kind}-{period}", "kind": kind, "period": period, "path": path, "generated_at": now.isoformat(timespec="seconds")})
    storage.save("reports_index.json", idx)


def _body(now, days, title):
    cut = (now - timedelta(days=days)).isoformat()
    clusters = _since(storage.load("clusters.json")["clusters"], "first_collected", cut)
    events = _since(storage.load("events.json")["events"], "collected_at", cut)
    forecasts = storage.load("forecasts.json")["forecasts"]
    revs = _since(storage.load("revisions.json")["revisions"], "date", cut)
    analyses = _load_or("analyses.json", {"analyses": []})["analyses"]
    logs = _since(_load_or("system_log.json", {"entries": []})["entries"], "time", cut)
    state = storage.load("world_state.json")
    L = [f"# PSYCHOHISTORY — {title}", "", f"Gerado em {now.isoformat(timespec='seconds')} · janela: últimos {days} dias",
         "", "> The future is not known. It is modeled.", "", "## Resumo operacional",
         f"- Eventos coletados na janela: {len(events)}", f"- Novos agrupamentos na janela: {len(clusters)}",
         f"- Previsões em aberto: {sum(f['status'] in ('active', 'awaiting_evidence', 'pending_review') for f in forecasts)}",
         f"- Previsões criadas na janela: {len(_since(forecasts, 'created_at', cut))}", f"- Revisões na janela: {len(revs)}", "",
         "## Destaques por dimensão (maior relevância)"]
    for dim, label in LABELS.items():
        top = sorted([c for c in clusters if c["category"] == dim], key=lambda c: -c["relevance"])[:3]
        L.append(f"### {label}")
        L += [f"- {_c(c['title'])} (relevância {c['relevance']}; {c['n_domains']} fonte(s); {'institucional' if c['evidence_level'] == 'institutional_source' else 'cobertura jornalística, não confirmada'})" for c in top] or ["- Sem agrupamentos na janela."]
    L += ["", "## Tendências emergentes (análises mais recentes)"]
    latest = {}
    for a in analyses:
        if a["status"] == "ok" and a["date"] >= cut[:10]:
            latest[a["dimension"]] = a
    L += [f"- [{LABELS.get(d, d)}] {_c(t)}" for d, a in latest.items() for t in a["emerging_trends"][:3]] or ["- Sem análises interpretativas na janela (ou modo degradado)."]
    L += ["", "## Mudanças de probabilidade"]
    L += [f"- {r['forecast_id']}: {r['previous_probability']} → {r['new_probability']} — {_c(r['justification'], 160)}" for r in revs] or ["- Nenhuma revisão na janela."]
    L += ["", "## Alertas estatísticos de indicadores"]
    L += [f"- {_c(a['label'])} ({a['country']}, {a['date']}): variação {a['change']} (z={a['zscore']})" for a in state.get("indicator_alerts", [])] or ["- Nenhum."]
    problems = [x for x in logs if x["level"] in ("WARNING", "ERROR")]
    L += ["", "## Saúde do sistema", f"- Avisos/erros na janela: {len(problems)}"]
    L += [f"  - {x['time'][:16]} [{x['level']}] {x['module']}: {_c(x['message'], 140)}" for x in problems[-8:]]
    return L, forecasts


def weekly_report(now=None):
    now = now or datetime.now(timezone.utc)
    iso = now.isocalendar()
    period = f"{iso[0]}-W{iso[1]:02d}"
    L, _ = _body(now, 7, f"Relatório semanal ({period})")
    L += ["", "## Limitações", "- Cobertura jornalística não é confirmação factual; relevância não é probabilidade.", ""]
    name = f"weekly_{period}.md"
    (storage.DATA_DIR / "historical_reports").mkdir(exist_ok=True)
    (storage.DATA_DIR / "historical_reports" / name).write_text("\n".join(L), encoding="utf-8")
    _register("weekly", period, f"historical_reports/{name}", now)
    return name


def monthly_report(now=None):
    now = now or datetime.now(timezone.utc)
    period = now.strftime("%Y-%m")
    L, forecasts = _body(now, 30, f"Relatório civilizacional mensal ({period})")
    acc = _load_or("accuracy.json", {})
    L += ["", "## Desempenho (Accuracy Engine)"]
    if acc.get("n_scored"):
        L += [f"- Previsões avaliadas (SIM/NÃO): {acc['n_scored']}; inconclusivas: {acc['n_inconclusive']}",
              f"- Brier médio: {acc['overall']['brier_mean']}; taxa de acerto: {acc['overall']['hit_rate']}", f"- {acc['evidence_statement']}"]
    else:
        L += ["- Nenhuma previsão resolvida com resultado SIM/NÃO ainda. O sistema não declara precisão não medida."]
    sc = _load_or("scenarios.json", {"runs": []})["runs"]
    L += ["", "## Cenários", f"- Última execução: {sc[-1]['id']} (status {sc[-1]['status']})" if sc else "- Ainda não gerados."]
    ledger = _load_or("integrity.json", {"registered": {}})
    L += ["", "## Integridade", f"- Previsões registradas no livro-razão: {len(ledger['registered'])}", ""]
    name = f"monthly_{period}.md"
    (storage.DATA_DIR / "historical_reports").mkdir(exist_ok=True)
    (storage.DATA_DIR / "historical_reports" / name).write_text("\n".join(L), encoding="utf-8")
    _register("monthly", period, f"historical_reports/{name}", now)
    return name