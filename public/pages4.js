"use strict";
/* Página: Prediction Markets — probabilidades implícitas de Kalshi/Polymarket como REFERÊNCIA externa. */
(function (P) {
  const h = P.h;
  P.pages.markets = { title: "Prediction Markets", render() {
    const d = P.data.markets;
    if (!d || !d.watch) return P.empty("mercados ainda não coletados (rode o workflow Daily Analysis após criar config/watchlist.json).");
    const root = h("div"), revs = P.revMap(), fc = P.list("forecasts", "forecasts");
    root.appendChild(h("p", { class: "note" }, "Mercados preditivos são referência externa: podem errar, ter pouca liquidez e viés de azarão. O sistema só usa mercados líquidos, converte o horizonte e limita o peso na previsão. Dados públicos de Kalshi e Polymarket; confira os termos de cada plataforma."));
    root.appendChild(h("p", { class: "muted small" }, "Atualizado: " + P.dt(d.updated_at) + ((d.errors || []).length ? " · falhas: " + d.errors.join("; ") : "")));
    for (const [id, w] of Object.entries(d.watch)) {
      const mine = fc.filter((f) => f.watch_id === id);
      const rows = w.matches || [];
      const hist = (d.history || []).filter((x) => x.watch_id === id);
      const bySeries = {};
      for (const x of hist) (bySeries[x.market_id] = bySeries[x.market_id] || []).push({ x: Date.parse(x.date), y: x.probability * 100 });
      const liquid = rows.filter((m) => m.liquid);
      const series = liquid.slice(0, 3).map((m, i) => ({ name: m.source + ": " + m.market_id, color: ["#22d3ee", "#f59e0b", "#34d399"][i], points: (bySeries[m.market_id] || []).sort((a, b) => a.x - b.x) }));
      root.appendChild(P.card(w.label,
        h("div", { class: "meta" }, `${P.dimLabel(w.category)} · ${w.rarity === "rare" ? "evento raro" : "evento comum"} · taxa de referência (premissa): ${w.base_rate != null ? P.pct(w.base_rate) : "n/d"}`),
        rows.length ? h("div", { class: "table-wrap" }, h("table", null, h("thead", null, h("tr", null, h("th", null, "Fonte"), h("th", null, "Mercado"), h("th", null, "Prob. SIM"), h("th", null, "Volume"), h("th", null, "Fecha em"), h("th", null, "Liquidez"))),
          h("tbody", null, ...rows.map((m) => h("tr", null, h("td", null, m.source), h("td", { class: "small" }, P.link(m.title, m.url)), h("td", null, P.pct(m.probability)), h("td", null, Math.round(m.volume)), h("td", null, Math.round(m.days_to_close) + " d"),
            h("td", null, m.liquid ? P.badge("ok", "st-active") : P.badge("baixa", "st-inconclusive"))))))) : P.empty("nenhum mercado encontrado para esta pergunta."),
        series.some((s) => s.points.length > 1) ? P.lineChart({ series, xFmt: (t) => new Date(t).toISOString().slice(5, 10), yFmt: (v) => P.num(v, 1) + "%", h: 200 }) : null,
        h("h4", null, "Nossa previsão"),
        mine.length ? h("ul", { class: "items" }, ...mine.map((f) => h("li", null, `${f.horizon_label}: ${P.pct(P.curProb(f, revs))}`, h("div", { class: "meta" }, `IA bruta ${P.pct(f.p_ai_raw)} · após encolhimento ${P.pct(f.p_ai_shrunk)}` + (f.p_market != null ? ` · mercado ${P.pct(f.p_market)} (peso ${f.blend_weight})` : "") + ` · ${f.id}`)))) : h("p", { class: "muted small" }, "Ainda não há previsão própria para esta pergunta.")));
    }
    return root;
  } };
})(window.PSY);