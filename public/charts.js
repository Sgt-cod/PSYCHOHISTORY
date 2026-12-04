"use strict";
/* Gráficos SVG sem dependências externas. */
(function (P) {
  const NS = "http://www.w3.org/2000/svg", h = P.h;
  P.svg = function (tag, attrs, ...kids) {
    const el = document.createElementNS(NS, tag);
    if (attrs) for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) el.setAttribute(k, String(v));
    for (const k of kids.flat(Infinity)) { if (k === null || k === undefined) continue; el.appendChild(k instanceof Node ? k : document.createTextNode(String(k))); }
    return el;
  };
  const S = P.svg;

  /* series: [{name,color,points:[{x,y}]}] */
  P.lineChart = function (o) {
    const w = o.w || 640, hh = o.h || 240, pad = { l: 46, r: 12, t: 12, b: 26 };
    const xFmt = o.xFmt || String, yFmt = o.yFmt || ((v) => P.num(v, 1));
    const pts = o.series.flatMap((s) => s.points);
    if (!pts.length) return P.empty(o.emptyMsg || "sem pontos para o gráfico.");
    let x0 = Math.min(...pts.map((p) => p.x)), x1 = Math.max(...pts.map((p) => p.x));
    let y0 = Math.min(...pts.map((p) => p.y)), y1 = Math.max(...pts.map((p) => p.y));
    if (o.yMin !== undefined) y0 = Math.min(y0, o.yMin);
    if (x0 === x1) { x0 -= 1; x1 += 1; }
    if (y0 === y1) { y0 -= 1; y1 += 1; }
    const sx = (x) => pad.l + ((x - x0) / (x1 - x0)) * (w - pad.l - pad.r);
    const sy = (y) => hh - pad.b - ((y - y0) / (y1 - y0)) * (hh - pad.t - pad.b);
    const svg = S("svg", { viewBox: `0 0 ${w} ${hh}`, class: "chart", role: "img", "aria-label": o.title || "gráfico" });
    for (let i = 0; i <= 4; i++) {
      const y = y0 + ((y1 - y0) * i) / 4;
      svg.appendChild(S("line", { x1: pad.l, x2: w - pad.r, y1: sy(y), y2: sy(y), class: "grid" }));
      svg.appendChild(S("text", { x: pad.l - 6, y: sy(y) + 4, class: "tick", "text-anchor": "end" }, yFmt(y)));
    }
    for (let i = 0; i <= 4; i++) {
      const x = x0 + ((x1 - x0) * i) / 4;
      svg.appendChild(S("text", { x: sx(x), y: hh - 8, class: "tick", "text-anchor": "middle" }, xFmt(x)));
    }
    for (const s of o.series) {
      if (!s.points.length) continue;
      svg.appendChild(S("polyline", { points: s.points.map((p) => sx(p.x) + "," + sy(p.y)).join(" "), fill: "none", stroke: s.color || "#22d3ee", "stroke-width": 2 }));
      for (const p of s.points) svg.appendChild(S("circle", { cx: sx(p.x), cy: sy(p.y), r: 3.5, fill: s.color || "#22d3ee", class: "pt" }, S("title", null, `${s.name}: ${xFmt(p.x)} → ${yFmt(p.y)}`)));
    }
    const legend = o.series.length > 1 || o.legend ? h("div", { class: "legend" }, ...o.series.map((s) =>
      h("span", { class: "leg" }, h("i", { style: { background: s.color || "#22d3ee" } }), s.name))) : null;
    return h("div", { class: "chart-wrap" }, svg, legend);
  };

  /* bins: [{mean_predicted, observed_frequency, n, reliable}] */
  P.calibrationChart = function (bins) {
    const w = 320, pad = 34, sz = w - pad - 10;
    const sc = (v) => pad + v * sz, sy = (v) => w - pad - v * sz;
    const svg = S("svg", { viewBox: `0 0 ${w} ${w}`, class: "chart sq", role: "img", "aria-label": "calibração" });
    svg.appendChild(S("rect", { x: pad, y: 10, width: sz, height: sz, class: "frame" }));
    svg.appendChild(S("line", { x1: sc(0), y1: sy(0), x2: sc(1), y2: sy(1), class: "diag" }));
    [0, 0.5, 1].forEach((v) => {
      svg.appendChild(S("text", { x: sc(v), y: w - 14, class: "tick", "text-anchor": "middle" }, P.num(v, 1)));
      svg.appendChild(S("text", { x: pad - 6, y: sy(v) + 4, class: "tick", "text-anchor": "end" }, P.num(v, 1)));
    });
    svg.appendChild(S("text", { x: w / 2, y: w - 2, class: "tick", "text-anchor": "middle" }, "probabilidade prevista"));
    for (const b of bins) svg.appendChild(S("circle", { cx: sc(b.mean_predicted), cy: sy(b.observed_frequency), r: 4 + Math.min(10, b.n), fill: "#22d3ee",
      opacity: b.reliable ? 0.9 : 0.35 }, S("title", null, `previsto ${P.num(b.mean_predicted)} · observado ${P.num(b.observed_frequency)} · n=${b.n}${b.reliable ? "" : " (amostra pequena)"}`)));
    return svg;
  };

  /* Medidor circular HUD. frac em [0,1] ou null (n/d). Mostra só dados reais. */
  P.gauge = function (o) {
    const R = 44, CIRC = 2 * Math.PI * R, frac = o.frac === null || o.frac === undefined || isNaN(o.frac) ? null : Math.max(0, Math.min(1, o.frac));
    const svg = S("svg", { viewBox: "0 0 120 120", class: "gauge", role: "img", "aria-label": o.label + ": " + o.text });
    for (let i = 0; i < 48; i++) { const a = (i / 48) * 2 * Math.PI, r1 = 54, r2 = i % 4 === 0 ? 49 : 51.5;
      svg.appendChild(S("line", { x1: 60 + r1 * Math.cos(a), y1: 60 + r1 * Math.sin(a), x2: 60 + r2 * Math.cos(a), y2: 60 + r2 * Math.sin(a), class: "gtick" })); }
    svg.appendChild(S("circle", { cx: 60, cy: 60, r: R, class: "gtrack" }));
    if (frac !== null) svg.appendChild(S("circle", { cx: 60, cy: 60, r: R, class: "gval", stroke: o.color || "#22d3ee", "stroke-dasharray": `${CIRC * frac} ${CIRC}`, transform: "rotate(-90 60 60)" }));
    svg.appendChild(S("text", { x: 60, y: 62, class: "gtext", "text-anchor": "middle" }, o.text));
    svg.appendChild(S("text", { x: 60, y: 78, class: "gsub", "text-anchor": "middle" }, o.sub || ""));
    return h("div", { class: "gauge-box" }, svg, h("div", { class: "gauge-label" }, o.label));
  };

  const ARROW = { positive: "#34d399", negative: "#f87171", ambiguous: "#fbbf24" };
  P.network = function (edges, variables) {
    const w = 560, hh = 460, cx = w / 2, cy = hh / 2, R = 185;
    const svg = S("svg", { viewBox: `0 0 ${w} ${hh}`, class: "chart net", role: "img", "aria-label": "mapa de dependências" });
    const defs = S("defs");
    for (const [k, c] of Object.entries(ARROW)) defs.appendChild(S("marker", { id: "arr-" + k, viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto-start-reverse" }, S("path", { d: "M0,0 L10,5 L0,10 z", fill: c })));
    svg.appendChild(defs);
    const pos = {};
    variables.forEach((v, i) => { const a = (2 * Math.PI * i) / variables.length - Math.PI / 2; pos[v] = { x: cx + R * Math.cos(a), y: cy + R * Math.sin(a), a }; });
    const op = { low: 0.35, medium: 0.65, high: 1 };
    for (const e of edges) {
      const a = pos[e.from], b = pos[e.to];
      if (!a || !b) continue;
      const mx = (a.x + b.x) / 2 + (b.y - a.y) * 0.12, my = (a.y + b.y) / 2 - (b.x - a.x) * 0.12;
      const dx = b.x - mx, dy = b.y - my, d = Math.hypot(dx, dy) || 1;
      svg.appendChild(S("path", { d: `M${a.x},${a.y} Q${mx},${my} ${b.x - (dx / d) * 9},${b.y - (dy / d) * 9}`, fill: "none", stroke: ARROW[e.direction] || "#94a3b8",
        "stroke-width": 1.6, opacity: op[e.strength] || 0.6, "marker-end": `url(#arr-${ARROW[e.direction] ? e.direction : "ambiguous"})` },
        S("title", null, `${e.from} → ${e.to} (${e.direction}, ${e.strength}, defasagem ${e.time_lag}) — hipótese: ${e.mechanism}`)));
    }
    for (const v of variables) {
      const p = pos[v], right = Math.cos(p.a) >= 0;
      svg.appendChild(S("circle", { cx: p.x, cy: p.y, r: 5, fill: "#22d3ee" }));
      svg.appendChild(S("text", { x: p.x + (right ? 9 : -9), y: p.y + 4, class: "tick lbl", "text-anchor": right ? "start" : "end" }, v.replace(/_/g, " ")));
    }
    return svg;
  };
})(window.PSY);