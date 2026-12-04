"use strict";
/* Páginas: Accuracy, Civilization Memory e System Log. */
(function (P) {
  const h = P.h;
  const clear = (el) => { while (el.firstChild) el.removeChild(el.firstChild); };

  function groupTable(title, g) {
    const keys = Object.keys(g || {});
    if (!keys.length) return null;
    return P.card(title, h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, h("th", null, "Grupo"), h("th", null, "n"), h("th", null, "Brier"), h("th", null, "Acerto"))),
      h("tbody", null, ...keys.map((k) => h("tr", null, h("td", null, P.DIMS[k] ? P.dimLabel(k) : k), h("td", null, g[k].n), h("td", null, P.num(g[k].brier_mean, 3)), h("td", null, P.pct(g[k].hit_rate))))))));
  }

  /* ---------------- ACCURACY ---------------- */
  P.pages.accuracy = { title: "Accuracy", render() {
    const a = P.data.accuracy, fc = P.list("forecasts", "forecasts"), root = h("div");
    const open = fc.filter((f) => P.OPEN.includes(f.status));
    const next = open.map((f) => f.verification_date).sort()[0];
    root.appendChild(h("p", { class: "note" }, "Brier Score = (probabilidade prevista − resultado observado)²; menor é melhor (0 = perfeito; 0,25 = palpite neutro de 50%)."));
    if (!a || !a.n_scored) {
      root.appendChild(P.card("Sem desempenho mensurável ainda", h("p", null, "Nenhuma previsão foi resolvida com resultado SIM/NÃO. O sistema não declara precisão que ainda não mediu."),
        h("ul", null, h("li", null, `Previsões em aberto: ${open.length}`), h("li", null, `Próxima data de verificação: ${next ? P.date(next) : "n/d"}`),
          h("li", null, `Avaliações registradas: ${a ? a.n_evaluated : 0} (inconclusivas: ${a ? a.n_inconclusive : 0})`))));
      return root;
    }
    root.appendChild(h("div", { class: "stats" }, P.stat("Brier (probabilidade inicial)", P.num(a.overall.brier_mean, 3), `n = ${a.n_scored}`), P.stat("Brier (probabilidade final)", P.num(a.overall_final_probability.brier_mean, 3), "após revisões"),
      P.stat("Taxa de acerto", P.pct(a.overall.hit_rate), `n = ${a.overall.n_hit_rate} (exclui p = 50%)`),
      P.stat("Skill vs. palpite neutro", a.baselines.skill_vs_neutral == null ? "n/d" : P.num(a.baselines.skill_vs_neutral, 2), ">0 = melhor que 50%"),
      P.stat("Skill vs. taxa histórica", a.baselines.skill_vs_stored_baseline == null ? "n/d" : P.num(a.baselines.skill_vs_stored_baseline, 2), "baseline armazenado")));
    root.appendChild(h("p", { class: a.learning_claim_allowed ? "note" : "warn" }, a.evidence_statement));
    if (a.improvement) root.appendChild(P.card("Evolução (descritiva)", h("p", null, `Brier 1ª metade: ${P.num(a.improvement.first_half_brier, 3)} · 2ª metade: ${P.num(a.improvement.second_half_brier, 3)} · Δ ${P.num(a.improvement.delta, 3)}`)));
    root.appendChild(P.card("Calibração (previsto × observado)", a.calibration.length ? P.calibrationChart(a.calibration) : P.empty("sem faixas."), h("p", { class: "muted small" }, "Pontos translúcidos = menos de 5 previsões na faixa (pouco confiáveis). Diagonal = calibração perfeita.")));
    root.appendChild(P.card("Evolução histórica do Brier acumulado", P.lineChart({ series: [{ name: "Brier acumulado", color: "#22d3ee", points: a.history.map((x) => ({ x: Date.parse(x.date), y: x.brier_mean })) }], xFmt: (t) => new Date(t).toISOString().slice(0, 10), yFmt: (v) => P.num(v, 2), yMin: 0 })));
    for (const t of [groupTable("Por categoria", a.by_category), groupTable("Por horizonte", a.by_horizon), groupTable("Por tipo", a.by_type), groupTable("Por modelo/método", a.by_model), groupTable("Por método de resolução", a.by_resolution_method)]) if (t) root.appendChild(t);
    if (a.calibration_review) root.appendChild(P.card("Revisão de calibração", h("p", { class: "small" }, a.calibration_review.status === "available" ? `Inclinação ${a.calibration_review.calibration_slope} · sugestão de encolhimento ${a.calibration_review.suggested_ai_shrinkage} (apenas sugestão)` : `Dados insuficientes (n=${a.calibration_review.n} de ${a.calibration_review.min_n}).`)));
    return root;
  } };

  /* ---------------- MEMORY ---------------- */
  P.pages.memory = { title: "Civilization Memory", render() {
    const root = h("div"), out = h("div");
    const q = h("input", { type: "search", placeholder: "Buscar por assunto…", "aria-label": "assunto" });
    const kind = h("select", null, h("option", { value: "events" }, "Acontecimentos"), h("option", { value: "clusters" }, "Agrupamentos"), h("option", { value: "forecasts" }, "Previsões"), h("option", { value: "reports" }, "Relatórios"));
    const cat = h("select", null, h("option", { value: "all" }, "Todas as categorias"), ...Object.keys(P.DIMS).map((d) => h("option", { value: d }, P.dimLabel(d))));
    const d1 = h("input", { type: "date", "aria-label": "de" }), d2 = h("input", { type: "date", "aria-label": "até" });
    const draw = () => {
      clear(out);
      const term = q.value.trim().toLowerCase(), k = kind.value, c = cat.value, a = d1.value, b = d2.value;
      const inRange = (s) => { const d = (s || "").slice(0, 10); return (!a || d >= a) && (!b || d <= b); };
      let rows = [];
      if (k === "events") rows = P.list("events", "events").filter((e) => (c === "all" || e.category_hint === c) && inRange(e.published_at || e.collected_at) && (!term || (e.title + " " + e.domain).toLowerCase().includes(term)))
        .sort((x, y) => ((y.published_at || y.collected_at) > (x.published_at || x.collected_at) ? 1 : -1)).map((e) => h("li", null, P.link(e.title, e.url), h("div", { class: "meta" }, `${e.domain} · publicado: ${P.date(e.published_at)} · coletado: ${P.date(e.collected_at)} · ${P.dimLabel(e.category_hint)}`)));
      if (k === "clusters") rows = P.list("clusters", "clusters").filter((x) => (c === "all" || x.category === c) && inRange(x.first_collected) && (!term || x.title.toLowerCase().includes(term)))
        .sort((x, y) => y.relevance - x.relevance).map((x) => h("li", null, x.title, h("div", { class: "meta" }, `${P.dimLabel(x.category)} · relevância ${P.num(x.relevance)} · ${x.n_articles} notícia(s) · ${P.date(x.first_collected)}`)));
      if (k === "forecasts") rows = P.list("forecasts", "forecasts").filter((f) => (c === "all" || f.category === c) && inRange(f.created_at) && (!term || f.description.toLowerCase().includes(term)))
        .sort((x, y) => (y.created_at > x.created_at ? 1 : -1)).map((f) => h("li", null, f.description, h("div", { class: "meta" }, `${f.id} · ${P.dimLabel(f.category)} · criada ${P.date(f.created_at)} · prob. original ${P.pct(f.probability)} · ${f.status}`)));
      if (k === "reports") rows = P.list("reports_index", "reports").filter((r) => inRange(r.generated_at) && (!term || (r.id + r.kind).toLowerCase().includes(term)))
        .sort((x, y) => (y.generated_at > x.generated_at ? 1 : -1)).map((r) => h("li", null, P.relLink(`${r.kind === "weekly" ? "Semanal" : "Mensal"} · ${r.period}`, "data/historical_reports/" + String(r.path).split("/").pop()), h("div", { class: "meta" }, "gerado em " + P.dt(r.generated_at))));
      out.appendChild(h("p", { class: "muted" }, `${rows.length} resultado(s)` + (rows.length > 100 ? " — mostrando 100" : "")));
      out.appendChild(rows.length ? h("ul", { class: "items" }, ...rows.slice(0, 100)) : P.empty("nada encontrado com estes filtros (eventos com mais de 120 dias ficam arquivados fora do painel)."));
    };
    for (const el of [q, kind, cat, d1, d2]) el.addEventListener(el === q ? "input" : "change", draw);
    root.appendChild(h("div", { class: "row wrap" }, q, kind, cat, d1, d2));
    root.appendChild(out); draw();
    return root;
  } };

  /* ---------------- LOG ---------------- */
  P.pages.log = { title: "System Log", render() {
    const root = h("div"), entries = P.list("system_log", "entries").slice().reverse(), area = h("div");
    const day = entries.filter((e) => P.daysAgo(e.time) <= 1);
    root.appendChild(h("div", { class: "stats" }, P.stat("Registros", entries.length, "últimos 1000 mantidos"), P.stat("Erros (24h)", day.filter((e) => e.level === "ERROR").length, "", day.some((e) => e.level === "ERROR") ? "bad" : "ok"),
      P.stat("Avisos (24h)", day.filter((e) => e.level === "WARNING").length), P.stat("Dados gerados em", P.data.manifest ? P.dt(P.data.manifest.generated_at) : "n/d", "publicação do painel")));
    const failed = Object.keys(P.errors);
    root.appendChild(P.card("Arquivos de dados", h("p", { class: "small" }, failed.length ? "Indisponíveis: " + failed.map((f) => f + ".json").join(", ") : "Todos os arquivos carregaram."),
      h("p", { class: "muted small" }, "Arquivos ausentes são normais antes da primeira execução do módulo correspondente.")));
    let lvl = "all", mod = "all";
    const draw = () => {
      clear(area);
      const rows = entries.filter((e) => (lvl === "all" || e.level === lvl) && (mod === "all" || e.module === mod)).slice(0, 200);
      area.appendChild(rows.length ? h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, h("th", null, "Hora (UTC)"), h("th", null, "Nível"), h("th", null, "Módulo"), h("th", null, "Mensagem"))),
        h("tbody", null, ...rows.map((e) => h("tr", { class: "lv-" + e.level }, h("td", null, P.dt(e.time)), h("td", null, e.level), h("td", null, e.module), h("td", { class: "small" }, e.message + (e.extra && Object.keys(e.extra).length ? " " + JSON.stringify(e.extra).slice(0, 220) : ""))))))) : P.empty("nenhum registro."));
    };
    const mods = Array.from(new Set(entries.map((e) => e.module)));
    root.appendChild(h("div", { class: "row" }, h("select", { onchange: (e) => { lvl = e.target.value; draw(); } }, h("option", { value: "all" }, "Todos os níveis"), ...["INFO", "WARNING", "ERROR"].map((l) => h("option", { value: l }, l))),
      h("select", { onchange: (e) => { mod = e.target.value; draw(); } }, h("option", { value: "all" }, "Todos os módulos"), ...mods.map((m) => h("option", { value: m }, m)))));
    root.appendChild(area); draw();
    return root;
  } };
})(window.PSY);