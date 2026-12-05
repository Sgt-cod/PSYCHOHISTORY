"use strict";
/* PSYCHOHISTORY Command Center — núcleo: carga de dados, helpers de DOM seguros e formatação.
   SEGURANÇA: nunca usa a API de HTML bruto; todo texto externo entra como textNode; URLs só http(s). */
(function () {
  const P = (window.PSY = { data: {}, errors: {}, pages: {} });
  P.FILES = ["world_state", "indicators", "events", "clusters", "analyses", "forecasts", "revisions",
    "evaluations", "accuracy", "scenarios", "system_log", "reports_index", "manifest", "markets", "manual_requests"];
  P.DIMS = {
    economy: { label: "Economia", color: "#22d3ee" }, geopolitics: { label: "Geopolítica", color: "#f59e0b" },
    technology: { label: "Tecnologia", color: "#818cf8" }, demography: { label: "Demografia", color: "#34d399" },
    environment: { label: "Meio ambiente", color: "#4ade80" }, society: { label: "Sociedade", color: "#f472b6" } };
  P.dimLabel = (d) => (P.DIMS[d] ? P.DIMS[d].label : d || "n/d");

  P.load = async function () {
    P.errors = {};
    await Promise.all(P.FILES.map(async (f) => {
      try {
        const r = await fetch("data/" + f + ".json?t=" + Date.now(), { cache: "no-store" });
        if (!r.ok) throw new Error("HTTP " + r.status);
        P.data[f] = await r.json();
      } catch (e) { P.data[f] = null; P.errors[f] = String(e && e.message ? e.message : e); }
    }));
  };
  P.list = (file, key) => { const d = P.data[file]; return d && Array.isArray(d[key]) ? d[key] : []; };

  P.safeUrl = function (u) {
    try { const x = new URL(String(u)); return x.protocol === "http:" || x.protocol === "https:" ? x.href : "#"; }
    catch (e) { return "#"; }
  };
  P.append = function (el, kids) {
    for (const k of kids.flat(Infinity)) {
      if (k === null || k === undefined || k === false) continue;
      el.appendChild(k instanceof Node ? k : document.createTextNode(String(k)));
    }
  };
  P.h = function (tag, attrs, ...kids) {
    const el = document.createElement(tag);
    if (attrs) for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
      else if (k === "href") { el.setAttribute("href", P.safeUrl(v)); el.setAttribute("rel", "noopener noreferrer"); el.setAttribute("target", "_blank"); }
      else el.setAttribute(k, String(v));
    }
    P.append(el, kids);
    return el;
  };
  const h = P.h;
  P.link = (text, url) => h("a", { href: url }, text);
  /* link interno só para relatórios gerados pelo próprio sistema (caminho fixo, sem '..') */
  P.relLink = function (text, path) {
    if (!/^data\/historical_reports\/[A-Za-z0-9_.-]+$/.test(path)) return document.createTextNode(text);
    const a = document.createElement("a");
    a.setAttribute("href", path); a.setAttribute("target", "_blank"); a.setAttribute("rel", "noopener"); a.textContent = text;
    return a;
  };
  P.pct = (p) => (p === null || p === undefined || isNaN(p) ? "n/d" : Math.round(p * 100) + "%");
  P.num = (x, d = 2) => (x === null || x === undefined || isNaN(x) ? "n/d" : Number(x).toFixed(d));
  P.date = (s) => (s ? String(s).slice(0, 10) : "n/d");
  P.dt = (s) => (s ? String(s).slice(0, 16).replace("T", " ") + " UTC" : "n/d");
  P.daysAgo = (s) => (Date.now() - Date.parse(s)) / 864e5;
  P.empty = (msg) => h("div", { class: "empty" }, "Sem dados — " + msg);
  P.badge = (text, cls) => h("span", { class: "badge " + (cls || "") }, text);
  P.card = (title, ...kids) => h("section", { class: "card" }, title ? h("h3", null, title) : null, ...kids);
  P.stat = (label, value, sub, cls) => h("div", { class: "stat " + (cls || "") },
    h("div", { class: "stat-label" }, label), h("div", { class: "stat-value" }, value), sub ? h("div", { class: "stat-sub" }, sub) : null);
  P.list_ul = (items) => (items && items.length ? h("ul", null, ...items.map((i) => h("li", null, i))) : h("p", { class: "muted" }, "—"));
  P.bars = function (items, max) {
    const m = max || Math.max(0.0001, ...items.map((i) => i.value || 0));
    return h("div", { class: "bars" }, ...items.map((i) => h("div", { class: "bar-row" },
      h("span", { class: "bar-label" }, i.label),
      h("span", { class: "bar-track" }, h("span", { class: "bar-fill", style: { width: Math.min(100, ((i.value || 0) / m) * 100) + "%", background: i.color || "" } })),
      h("span", { class: "bar-val" }, i.text !== undefined ? i.text : P.num(i.value)))));
  };

  /* ---- dados derivados ---- */
  P.revMap = function () {
    const m = {};
    for (const r of P.list("revisions", "revisions")) (m[r.forecast_id] = m[r.forecast_id] || []).push(r);
    return m;
  };
  P.curProb = function (f, revs) {
    const r = (revs || P.revMap())[f.id];
    return r && r.length ? r[r.length - 1].new_probability : f.probability;
  };
  P.latestAnalyses = function () {
    const out = {};
    for (const a of P.list("analyses", "analyses")) {
      const c = out[a.dimension];
      if (!c || a.date > c.date || (a.date === c.date && a.status === "ok")) out[a.dimension] = a;
    }
    return out;
  };
  P.OPEN = ["active", "awaiting_evidence", "pending_review"];
  P.recentClusters = function (days) {
    return P.list("clusters", "clusters").filter((c) => c.first_collected && P.daysAgo(c.first_collected) <= days);
  };
  /* Índice heurístico de ATENÇÃO sistêmica: média do componente "impacto" ponderada pela relevância dos
     agrupamentos recentes (70%) + alertas estatísticos de indicadores (30%). NÃO é probabilidade nem calibrado. */
  P.attention = function (clusters) {
    const cs = clusters.filter((c) => c.relevance_components);
    if (!cs.length) return null;
    const w = cs.reduce((s, c) => s + c.relevance, 0);
    return w > 0 ? cs.reduce((s, c) => s + c.relevance * c.relevance_components.impact, 0) / w : null;
  };
  P.riskIndex = function () {
    const rec = P.recentClusters(7).sort((a, b) => b.relevance - a.relevance).slice(0, 50);
    const att = P.attention(rec);
    if (att === null) return null;
    const ws = P.data.world_state;
    const alerts = ws && Array.isArray(ws.indicator_alerts) ? ws.indicator_alerts.length : 0;
    return { index: Math.round(100 * (0.7 * att + 0.3 * Math.min(1, alerts / 5))), attention: att, alerts, n: rec.length };
  };
  P.firstUrl = function (cluster) {
    const ev = P.list("events", "events");
    if (!ev.length || !cluster.event_ids) return null;
    const ids = new Set(cluster.event_ids);
    const e = ev.find((x) => ids.has(x.id));
    return e ? e.url : null;
  };
})();