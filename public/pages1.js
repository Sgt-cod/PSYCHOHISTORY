"use strict";
/* Páginas: Global Overview, Global Trends, Risk Monitor. */
(function (P) {
  const h = P.h;
  const clear = (el) => { while (el.firstChild) el.removeChild(el.firstChild); };

  P.clusterList = function (clusters, n) {
    if (!clusters.length) return P.empty("nenhum agrupamento.");
    return h("ul", { class: "items" }, ...clusters.slice(0, n || 8).map((c) => {
      const url = P.firstUrl(c);
      return h("li", null, url ? P.link(c.title, url) : c.title,
        h("div", { class: "meta" }, `${P.dimLabel(c.category)} · relevância ${P.num(c.relevance)} · ${c.n_domains} fonte(s) · ${c.evidence_level === "institutional_source" ? "fonte institucional" : "cobertura jornalística (não confirmada)"} · ${P.date(c.first_collected)}`));
    }));
  };

  function perDaySeries(days) {
    const t0 = Date.now() - days * 864e5, by = {};
    for (const c of P.list("clusters", "clusters")) {
      if (!c.first_collected || Date.parse(c.first_collected) < t0) continue;
      const d = c.first_collected.slice(0, 10);
      ((by[c.category] = by[c.category] || {})[d] = (by[c.category][d] || 0) + 1);
    }
    return Object.keys(by).map((cat) => ({ name: P.dimLabel(cat), color: (P.DIMS[cat] || {}).color || "#94a3b8",
      points: Object.entries(by[cat]).sort().map(([d, n]) => ({ x: Date.parse(d), y: n })) }));
  }
  const dayFmt = (ts) => new Date(ts).toISOString().slice(5, 10);

  /* ---------------- OVERVIEW (HUD) ---------------- */
  P.pages.overview = { title: "Global Overview", render() {
    const ws = P.data.world_state, fc = P.list("forecasts", "forecasts"), acc = P.data.accuracy, risk = P.riskIndex();
    const active = fc.filter((f) => P.OPEN.includes(f.status)).length;
    const closed = fc.filter((f) => ["resolved", "inconclusive"].includes(f.status)).length;
    const recent = P.recentClusters(7);
    const root = h("div", { class: "hud-page" });
    const alerts = [];
    if (ws && ws.integrity_ok === false) alerts.push(h("li", { class: "bad" }, "ALERTA DE INTEGRIDADE: alteração retroativa detectada em previsões. Veja o relatório semanal e o System Log."));
    const degraded = Object.values(P.latestAnalyses()).filter((a) => a.status === "degraded");
    if (degraded.length) alerts.push(h("li", { class: "warn" }, `${degraded.length} análise(s) em modo degradado (sem IA) na última execução.`));
    for (const a of (ws && ws.indicator_alerts) || []) alerts.push(h("li", null, `${a.label} (${a.country}, ${a.date}): variação ${P.num(a.change, 2)} fora do padrão histórico (z=${P.num(a.zscore, 1)}).`));

    root.appendChild(h("div", { class: "stats" },
      P.stat("Status do sistema", ws ? (ws.status || "n/d") : "sem dados", ws ? "Atualizado: " + P.dt(ws.last_update) : "world_state.json indisponível", ws && ws.status === "observing" ? "ok" : "warn"),
      P.stat("Eventos monitorados", ws && ws.events_monitored != null ? ws.events_monitored : "n/d", "total acumulado"),
      P.stat("Agrupamentos", ws && ws.clusters != null ? ws.clusters : "n/d", "eventos relacionados unificados"),
      P.stat("Previsões ativas", fc.length ? active : "n/d", fc.length ? `${closed} concluída(s)` : "nenhuma previsão ainda")));

    /* mapa + medidores */
    const detail = h("div", { class: "map-detail" }, h("p", { class: "muted" }, "Toque em um país destacado ou em uma bolha para ver os agrupamentos."));
    const inst = recent.length ? recent.filter((c) => c.evidence_level === "institutional_source").length / recent.length : null;
    const gauges = h("div", { class: "gauges" },
      P.gauge({ label: "Atenção sistêmica", frac: risk ? risk.index / 100 : null, text: risk ? String(risk.index) : "n/d", sub: "/100 heurístico", color: risk && risk.index >= 60 ? "#f59e0b" : "#22d3ee" }),
      P.gauge({ label: "Previsões encerradas", frac: fc.length ? closed / fc.length : null, text: fc.length ? `${closed}/${fc.length}` : "n/d", sub: "resolvidas ou inconclusivas", color: "#3b82f6" }),
      P.gauge({ label: "Taxa de acerto", frac: acc && acc.n_scored > 0 ? acc.overall.hit_rate : null, text: acc && acc.n_scored > 0 ? P.pct(acc.overall.hit_rate) : "n/d", sub: acc && acc.n_scored > 0 ? `n=${acc.n_scored}` : "sem avaliações", color: "#34d399" }),
      P.gauge({ label: "Fontes institucionais", frac: inst, text: inst === null ? "n/d" : P.pct(inst), sub: "agrupamentos 7 dias", color: "#818cf8" }));
    root.appendChild(h("div", { class: "hero" },
      P.card("Globo — países citados (7 dias)",
        P.globe(recent, (iso, name, list) => { clear(detail); detail.appendChild(h("h4", null, name)); detail.appendChild(P.clusterList(list.sort((a, b) => b.relevance - a.relevance), 6)); }),
        detail, h("p", { class: "muted small" }, "País citado ≠ país onde o evento ocorreu necessariamente. No zoom: cor = relevância média; tamanho do ponto = nº de agrupamentos. Posições aproximadas.")),
      h("div", { class: "side" }, P.card("Medidores", gauges, h("p", { class: "muted small" }, "Atenção sistêmica é heurística (não é probabilidade). Medidores sem dados aparecem vazios.")),
        P.card("Alertas relevantes", alerts.length ? h("ul", { class: "items" }, ...alerts) : P.empty("nenhum alerta ativo.")))));

    /* feed ao vivo + distribuição */
    const feed = P.list("events", "events").slice().sort((a, b) => ((b.collected_at || "") > (a.collected_at || "") ? 1 : -1)).slice(0, 7);
    const dist = Object.keys(P.DIMS).map((d) => ({ label: P.dimLabel(d), value: recent.filter((c) => c.category === d).length, color: P.DIMS[d].color }));
    root.appendChild(h("div", { class: "cols" },
      P.card("Feed de observação", feed.length ? h("ul", { class: "feed" }, ...feed.map((e) => h("li", null, h("span", { class: "ts" }, P.date(e.collected_at).slice(5) + " ›"), " ", P.link(e.title, e.url), h("span", { class: "muted small" }, " · " + e.domain)))) : P.empty("nenhum evento coletado.")),
      P.card("Agrupamentos por dimensão (7 dias)", recent.length ? P.bars(dist, Math.max(1, ...dist.map((x) => x.value))) : P.empty("sem agrupamentos recentes."))));
    root.appendChild(h("div", { class: "cols" },
      P.card("Tendências emergentes (análises mais recentes)", (() => {
        const rows = Object.values(P.latestAnalyses()).filter((a) => a.status === "ok" && a.emerging_trends.length);
        return rows.length ? h("ul", { class: "items" }, ...rows.flatMap((a) => a.emerging_trends.slice(0, 2).map((t) => h("li", null, P.badge(P.dimLabel(a.dimension)), " ", t)))) : P.empty("sem análises interpretativas disponíveis.");
      })()),
      P.card("Agrupamentos novos por dia (30 dias)", P.lineChart({ series: perDaySeries(30), xFmt: dayFmt, yFmt: (v) => P.num(v, 0), emptyMsg: "sem agrupamentos no período." }),
        h("p", { class: "muted small" }, "Mede volume de cobertura coletada, não probabilidade de ocorrência."))));
    return root;
  } };

  /* ---------------- TRENDS ---------------- */
  P.pages.trends = { title: "Global Trends", render() {
    const root = h("div"), area = h("div");
    let dim = "economy", code = null, country = "WLD";
    const nav = h("div", { class: "tabs" });
    const draw = () => {
      clear(nav);
      for (const d of Object.keys(P.DIMS)) nav.appendChild(h("button", { class: "tab" + (d === dim ? " on" : ""), onclick: () => { dim = d; draw(); } }, P.dimLabel(d)));
      clear(area);
      const cs = P.list("clusters", "clusters").filter((c) => c.category === dim);
      const t0 = Date.now() - 30 * 864e5, by = {};
      for (const c of cs) if (Date.parse(c.first_collected) >= t0) { const d = c.first_collected.slice(0, 10); by[d] = (by[d] || 0) + 1; }
      area.appendChild(P.card("Agrupamentos por dia — " + P.dimLabel(dim), P.lineChart({ series: [{ name: P.dimLabel(dim), color: P.DIMS[dim].color,
        points: Object.entries(by).sort().map(([d, n]) => ({ x: Date.parse(d), y: n })) }], xFmt: dayFmt, yFmt: (v) => P.num(v, 0), emptyMsg: "sem agrupamentos nesta categoria." })));
      const a = P.latestAnalyses()[dim];
      area.appendChild(P.card("Análise mais recente" + (a ? " — " + P.date(a.date) : ""), !a ? P.empty("ainda não há análise desta dimensão.") : h("div", null,
        a.status !== "ok" ? h("p", { class: "warn" }, "Modo degradado (sem IA): " + (a.degraded_reason || "")) : h("p", { class: "muted small" }, "Modelo: " + a.model + (a.insufficient_evidence ? " · evidência insuficiente declarada" : "")),
        h("p", null, a.summary),
        h("div", { class: "cols" }, h("div", null, h("h4", null, "Tendências emergentes"), P.list_ul(a.emerging_trends)),
          h("div", null, h("h4", null, "Estabilidade"), P.list_ul(a.stability_factors)), h("div", null, h("h4", null, "Instabilidade"), P.list_ul(a.instability_factors))),
        h("div", { class: "cols" }, h("div", null, h("h4", null, "Possíveis consequências (hipóteses)"), P.list_ul(a.possible_consequences)),
          h("div", null, h("h4", null, "Relações com outras dimensões"), P.list_ul(a.cross_dimension_links)), h("div", null, h("h4", null, "Incertezas"), P.list_ul(a.uncertainties))))));
      area.appendChild(P.card("Eventos de maior relevância", P.clusterList(cs.slice().sort((x, y) => y.relevance - x.relevance), 8)));
      const series = (P.data.indicators && P.data.indicators.series) || {};
      const codes = Object.keys(series).filter((k) => Object.keys(series[k].countries || {}).length);
      if (!code || !series[code]) code = codes[0];
      const box = h("div");
      if (!codes.length) box.appendChild(P.empty("indicadores ainda não coletados."));
      else {
        const sel = h("select", { onchange: (e) => { code = e.target.value; country = "WLD"; draw(); } }, ...codes.map((k) => h("option", { value: k, selected: k === code ? "selected" : null }, series[k].label)));
        const cs2 = Object.keys(series[code].countries);
        if (!cs2.includes(country)) country = cs2[0];
        const sel2 = h("select", { onchange: (e) => { country = e.target.value; draw(); } }, ...cs2.map((k) => h("option", { value: k, selected: k === country ? "selected" : null }, k)));
        const pts = series[code].countries[country].map((p) => ({ x: Number(p.date), y: p.value }));
        box.appendChild(h("div", { class: "row" }, sel, sel2));
        box.appendChild(P.lineChart({ series: [{ name: series[code].label + " (" + country + ")", color: "#22d3ee", points: pts }], xFmt: (x) => String(Math.round(x)) }));
        box.appendChild(h("p", { class: "muted small" }, `Fonte: World Bank API · ${(series[code].revisions_log || []).length} revisão(ões) de valores já publicados registrada(s).`));
      }
      area.appendChild(P.card("Indicadores", box));
    };
    root.appendChild(nav); root.appendChild(area); draw();
    return root;
  } };

  /* ---------------- RISK ---------------- */
  const RISK_CATS = [["economy", "Econômico"], ["geopolitics", "Geopolítico"], ["technology", "Tecnológico"], ["environment", "Ambiental"], ["society", "Institucional/social"]];
  P.pages.risk = { title: "Risk Monitor", render() {
    const root = h("div"), risk = P.riskIndex(), recent = P.recentClusters(7), la = P.latestAnalyses();
    root.appendChild(h("div", { class: "stats" },
      P.stat("Índice de risco sistêmico", risk ? risk.index + "/100" : "n/d", risk ? `${risk.n} agrupamentos · ${risk.alerts} alerta(s) de indicador` : "sem agrupamentos com componentes de relevância"),
      P.stat("Método", "heurístico", "70% atenção ponderada por relevância + 30% alertas estatísticos")));
    root.appendChild(h("p", { class: "note" }, "O índice mede ATENÇÃO a eventos de alto impacto na cobertura coletada. Não é probabilidade, não foi calibrado e depende da amostra de fontes."));
    const items = RISK_CATS.map(([d, label]) => { const cs = recent.filter((c) => c.category === d); const a = P.attention(cs);
      return { label, value: a === null ? 0 : a, text: a === null ? "n/d" : P.num(a), color: (P.DIMS[d] || {}).color, d, cs }; });
    root.appendChild(P.card("Atenção por categoria de risco (7 dias)", P.bars(items, 1)));
    for (const it of items) root.appendChild(P.card(it.label, !it.cs.length ? P.empty("sem agrupamentos recentes nesta categoria.") : h("div", null,
      P.clusterList(it.cs.slice().sort((a, b) => b.relevance - a.relevance), 3),
      la[it.d] && la[it.d].status === "ok" && la[it.d].instability_factors.length ? h("div", null, h("h4", null, "Fatores de instabilidade (análise)"), P.list_ul(la[it.d].instability_factors.slice(0, 3))) : null)));
    const al = (P.data.world_state && P.data.world_state.indicator_alerts) || [];
    root.appendChild(P.card("Alertas estatísticos de indicadores", al.length ? h("ul", { class: "items" }, ...al.map((a) => h("li", null, `${a.label} (${a.country}) ${a.date}: ${P.num(a.previous, 2)} → ${P.num(a.value, 2)} · z=${P.num(a.zscore, 1)}`))) : P.empty("nenhum alerta.")));
    return root;
  } };
})(window.PSY);