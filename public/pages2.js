"use strict";
/* Páginas: Predictions e Future Scenarios. */
(function (P) {
  const h = P.h;
  const clear = (el) => { while (el.firstChild) el.removeChild(el.firstChild); };
  const STATUS = { active: "ativa", awaiting_evidence: "aguardando evidência", pending_review: "revisão pendente", resolved: "concluída", inconclusive: "inconclusiva" };
  const RESULT = { confirmed: "confirmada", not_confirmed: "não confirmada", inconclusive: "inconclusiva", partial: "parcial" };
  const LEVEL = { low: "baixa", medium: "média", high: "alta" };

  function evidenceItem(e) {
    if (e.title) return h("li", null, e.title, h("span", { class: "meta" }, e.relevance !== undefined ? " · relevância " + P.num(e.relevance) : ""));
    if (e.points) return h("li", null, `${e.indicator || ""} ${e.country || ""}: ` + e.points.map((p) => `${p.date}=${P.num(p.value, 2)}`).join(", "));
    return h("li", null, [e.type, e.note, e.source].filter(Boolean).join(" · ") || "—");
  }

  function forecastCard(f, revs, ev) {
    const cur = P.curProb(f, { [f.id]: revs[f.id] }), mine = revs[f.id] || [];
    const det = h("details", null, h("summary", null, "Detalhes, evidências e histórico"),
      h("h4", null, "Critério de resolução"), h("p", null, f.resolution_criteria || "—"),
      h("h4", null, "Evidências"), f.evidence && f.evidence.length ? h("ul", null, ...f.evidence.map(evidenceItem)) : h("p", { class: "muted" }, "—"),
      h("h4", null, "Fontes"), f.sources && f.sources.length ? h("ul", null, ...f.sources.map((s) => h("li", null, P.link(s.title || s.url, s.url)))) : h("p", { class: "muted" }, "—"),
      h("div", { class: "cols" }, h("div", null, h("h4", null, "Premissas"), P.list_ul(f.assumptions)), h("div", null, h("h4", null, "Fatores que invalidariam"), P.list_ul(f.invalidating_factors)),
        h("div", null, h("h4", null, "Cenários alternativos"), P.list_ul(f.alternative_scenarios))),
      f.analysis_summary ? h("div", null, h("h4", null, "Resumo da análise" + (f.insufficient_evidence ? " (evidência insuficiente)" : "")), h("p", null, f.analysis_summary),
        h("div", { class: "cols" }, h("div", null, h("h4", null, "A favor"), P.list_ul(f.supporting_factors)), h("div", null, h("h4", null, "Contra"), P.list_ul(f.opposing_factors))),
        f.request_text ? h("p", { class: "muted small" }, "Pedido original: “" + f.request_text + "”") : null) : null,
      h("h4", null, "Método"), h("p", { class: "small" }, f.method || "—"),
      f.p_ai_raw != null ? h("div", null, h("h4", null, "Cálculo da probabilidade"), h("ul", { class: "small" },
        h("li", null, "IA (bruta): " + P.pct(f.p_ai_raw)), h("li", null, "Após encolhimento rumo à taxa de referência" + (f.base_rate != null ? " (" + P.pct(f.base_rate) + ")" : "") + ": " + P.pct(f.p_ai_shrunk)),
        f.p_market != null ? h("li", null, `Mercados preditivos: ${P.pct(f.p_market)} · peso ${f.blend_weight}`) : null,
        f.base_rate_reasoning ? h("li", null, "Base da taxa de referência: " + f.base_rate_reasoning) : null)) : null,
      h("h4", null, "Histórico de revisões (original preservado)"),
      h("ul", null, h("li", null, `${P.date(f.created_at)} · original: ${P.pct(f.probability)}`), ...mine.map((r) => h("li", null, `${P.date(r.date)} · ${P.pct(r.previous_probability)} → ${P.pct(r.new_probability)} · ${r.justification}`))),
      ev ? h("div", null, h("h4", null, "Avaliação"), h("p", null, `${RESULT[ev.result] || ev.result} · método: ${ev.resolution_method}` + (ev.brier_initial != null ? ` · Brier ${P.num(ev.brier_initial, 3)}` : "")),
        ev.evidence && ev.evidence.length ? h("ul", null, ...ev.evidence.map((e) => h("li", null, e.url ? P.link(e.title || e.source || e.url, e.url) : (e.note || "—")))) : null) : null);
    return h("article", { class: "card forecast" },
      h("div", { class: "row between" }, h("span", { class: "muted small" }, f.id), h("span", null, P.badge(STATUS[f.status] || f.status, "st-" + f.status), " ", P.badge(f.type === "ai_analysis" ? "IA" : "estatística"), " ", f.origin === "manual" ? P.badge("manual") : null, f.origin === "manual" ? " " : null, P.badge(P.dimLabel(f.category)))),
      h("h4", { class: "desc" }, f.description),
      f.reference ? h("p", { class: "note small" }, `Previsão sobre o dado de ${f.reference.year + 1} que o World Bank ainda vai publicar (indicadores anuais saem com meses de defasagem). Não é previsão sobre um fato já conhecido: o resultado só existe após a publicação.`) : null,
      h("div", { class: "prob" }, h("span", { class: "prob-num" }, P.pct(cur)), h("span", { class: "bar-track" }, h("span", { class: "bar-fill", style: { width: Math.round(cur * 100) + "%" } }))),
      h("div", { class: "meta" }, `Horizonte: ${f.horizon_label || f.horizon_days + " dias"} · verificação: ${P.date(f.verification_date)} · qualidade dos dados: ${LEVEL[f.data_quality] || f.data_quality} · confiança na análise: ${LEVEL[f.analysis_confidence] || f.analysis_confidence}`),
      det);
  }

  P.pages.predictions = { title: "Predictions", render() {
    const fc = P.list("forecasts", "forecasts"), reqs = P.list("manual_requests", "requests").slice(-6).reverse();
    const RS = { created: "criada", rejected: "rejeitada", duplicate: "duplicada", error: "erro" };
    const reqCard = reqs.length ? P.card("Pedidos manuais recentes", h("ul", { class: "items" }, ...reqs.map((r) => h("li", null, `“${r.text}” — ${RS[r.status] || r.status}`,
      h("div", { class: "meta" }, `${P.date(r.created_at)} · ${r.horizon_days} dias` + (r.forecast_id ? ` · ${r.forecast_id}` : "") + (r.reason ? ` · ${r.reason}` : "")))))) : null;
    if (!fc.length) return h("div", null, reqCard, P.empty("nenhuma previsão registrada ainda (rode o workflow Daily Analysis)."));
    const revs = P.revMap(), evs = {};
    for (const e of P.list("evaluations", "evaluations")) evs[e.forecast_id] = e;
    let st = "all", cat = "all";
    const root = h("div"), list = h("div"), bar = h("div", { class: "row" });
    const draw = () => {
      clear(list);
      const rows = fc.filter((f) => (st === "all" || (st === "open" ? P.OPEN.includes(f.status) : !P.OPEN.includes(f.status))) && (cat === "all" || f.category === cat))
        .sort((a, b) => (a.created_at < b.created_at ? 1 : -1));
      list.appendChild(h("p", { class: "muted" }, `${rows.length} previsão(ões)`));
      for (const f of rows) list.appendChild(forecastCard(f, revs, evs[f.id]));
    };
    bar.appendChild(h("select", { onchange: (e) => { st = e.target.value; draw(); } }, h("option", { value: "all" }, "Todos os status"), h("option", { value: "open" }, "Em aberto"), h("option", { value: "closed" }, "Encerradas")));
    bar.appendChild(h("select", { onchange: (e) => { cat = e.target.value; draw(); } }, h("option", { value: "all" }, "Todas as categorias"), ...Object.keys(P.DIMS).map((d) => h("option", { value: d }, P.dimLabel(d)))));
    if (reqCard) root.appendChild(reqCard);
    root.appendChild(h("p", { class: "note" }, "Probabilidade ≠ confiança na análise. Previsões originais nunca são sobrescritas: mudanças aparecem como revisões."));
    root.appendChild(bar); root.appendChild(list); draw();
    return root;
  } };

  /* ---------------- SCENARIOS ---------------- */
  P.pages.scenarios = { title: "Future Scenarios", render() {
    const runs = P.list("scenarios", "runs");
    if (!runs.length) return P.empty("cenários ainda não gerados (rode Monthly Evaluation com force_scenarios = 1).");
    const r = runs[runs.length - 1];
    let year = r.years[0];
    const root = h("div"), area = h("div"), tabs = h("div", { class: "tabs" });
    root.appendChild(h("p", { class: "note" }, r.disclaimer));
    root.appendChild(h("p", { class: "muted small" }, `Execução ${r.id} · ${P.dt(r.created_at)} · modelo: ${r.model || "sem IA"} · status: ${r.status}`));
    if (r.status !== "ok") root.appendChild(h("p", { class: "warn" }, "Modo degradado: " + (r.caveats || []).join(" ")));
    const NAMES = { continuity: "Continuidade", acceleration: "Aceleração", rupture: "Ruptura" };
    const draw = () => {
      clear(tabs); clear(area);
      for (const y of r.years) tabs.appendChild(h("button", { class: "tab" + (y === year ? " on" : ""), onclick: () => { year = y; draw(); } }, String(y)));
      const an = r.anchors;
      area.appendChild(P.card("Âncoras quantitativas — " + year, !an ? P.empty("dados insuficientes para projeção.") : h("div", null,
        h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, h("th", null, "Cenário"), h("th", null, "PIB real mundial (índice, base 100)"), h("th", null, "População mundial (bilhões)"), h("th", null, "Premissas (condicionais)"))),
          h("tbody", null, ...Object.keys(an.scenarios).map((k) => { const s = an.scenarios[k], g = s.gdp_index.by_year[year], p = s.population.by_year[year];
            return h("tr", null, h("td", null, NAMES[k] || k), h("td", null, g ? `${P.num(g.median, 0)} (${P.num(g.p10, 0)}–${P.num(g.p90, 0)})` : "n/d"),
              h("td", null, p ? `${P.num(p.median, 2)} (${P.num(p.p10, 2)}–${P.num(p.p90, 2)})` : "n/d"),
              h("td", { class: "small" }, `Δ crescimento ${s.parameters.gdp_growth_delta_pp} p.p.; choque ${s.parameters.shock_pct}%; Δ pop. ${s.parameters.pop_growth_delta_pp} p.p.`)); })))),
        h("p", { class: "muted small" }, "Mediana (p10–p90) de simulação Monte Carlo. Intervalos são do modelo, não probabilidades de cenário."),
        h("ul", { class: "small muted" }, ...an.assumptions.map((a) => h("li", null, a))))));
      if (!r.scenarios) area.appendChild(P.card("Narrativas", P.empty("narrativa por IA indisponível nesta execução.")));
      else area.appendChild(h("div", { class: "cols3" }, ...r.scenarios.map((s) => { const cons = (s.consequences.find((c) => c.year === year) || { items: [] }).items;
        return h("section", { class: "card" }, h("h3", null, NAMES[s.id] || s.name), h("p", { class: "meta" }, s.name),
          h("p", null, "Plausibilidade: ", P.badge(LEVEL[s.plausibility] || s.plausibility), " ", s.plausibility_rationale),
          h("h4", null, "Premissas"), P.list_ul(s.premises), h("h4", null, "Variáveis-chave"), P.list_ul(s.key_variables), h("h4", null, "Gatilhos"), P.list_ul(s.triggers),
          h("h4", null, "Consequências possíveis em " + year), P.list_ul(cons), h("h4", null, "Pontos de ruptura"), P.list_ul(s.breakpoints), h("h4", null, "Fatores que alterariam a trajetória"), P.list_ul(s.altering_factors)); })));
      if (an && an.sensitivity) area.appendChild(P.card("Análise de sensibilidade", h("p", { class: "small" }, an.sensitivity.variable),
        h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, h("th", null, "Δ crescimento (p.p.)"), h("th", null, "Índice de PIB"))),
          h("tbody", null, ...an.sensitivity.points.map((p) => h("tr", null, h("td", null, p.gdp_growth_delta_pp), h("td", null, P.num(p.gdp_index, 1)))))))));
      const edges = (r.dependency_map && r.dependency_map.edges) || [];
      area.appendChild(P.card("Mapa de dependências entre variáveis", !edges.length ? P.empty("mapa não gerado nesta execução.") : h("div", null,
        h("p", { class: "note" }, "Hipóteses mecanísticas plausíveis, não causalidade comprovada. Verde = efeito positivo, vermelho = negativo, âmbar = ambíguo; opacidade = força."),
        P.network(edges, Array.from(new Set(edges.flatMap((e) => [e.from, e.to])))),
        h("details", null, h("summary", null, "Lista de relações"), h("ul", null, ...edges.map((e) => h("li", null, `${e.from} → ${e.to} (${e.direction}, ${e.strength}, ${e.time_lag}): ${e.mechanism}`)))))));
    };
    root.appendChild(tabs); root.appendChild(area); draw();
    return root;
  } };
})(window.PSY);