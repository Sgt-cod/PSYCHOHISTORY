"use strict";
/* Mapa-múndi interativo (projeção equiretangular, sem contornos): bolhas nos centroides aproximados dos países
   citados em agrupamentos de notícias. Posições aproximadas; tamanho = nº de agrupamentos; cor = relevância média. */
(function (P) {
  const C = {
    USA: ["Estados Unidos", 39, -98], CAN: ["Canadá", 56, -106], MEX: ["México", 23, -102], BRA: ["Brasil", -10, -52], ARG: ["Argentina", -34, -64],
    VEN: ["Venezuela", 7, -66], COL: ["Colômbia", 4, -72], CHL: ["Chile", -33, -71], CUB: ["Cuba", 22, -79], GBR: ["Reino Unido", 54, -2],
    FRA: ["França", 46, 2], DEU: ["Alemanha", 51, 10], ITA: ["Itália", 42, 12], ESP: ["Espanha", 40, -4], POL: ["Polônia", 52, 19],
    UKR: ["Ucrânia", 49, 32], RUS: ["Rússia", 60, 90], NLD: ["Países Baixos", 52, 5], SWE: ["Suécia", 62, 15], HUN: ["Hungria", 47, 19],
    CHN: ["China", 35, 103], JPN: ["Japão", 36, 138], IND: ["Índia", 21, 78], PAK: ["Paquistão", 30, 70], KOR: ["Coreia do Sul", 36, 128],
    PRK: ["Coreia do Norte", 40, 127], TWN: ["Taiwan", 23.7, 121], IDN: ["Indonésia", -2, 118], VNM: ["Vietnã", 16, 107], PHL: ["Filipinas", 12, 122],
    AFG: ["Afeganistão", 34, 66], MMR: ["Mianmar", 21, 96], BGD: ["Bangladesh", 24, 90], ISR: ["Israel", 31, 35], IRN: ["Irã", 32, 53],
    IRQ: ["Iraque", 33, 44], SYR: ["Síria", 35, 38], SAU: ["Arábia Saudita", 24, 45], TUR: ["Turquia", 39, 35], LBN: ["Líbano", 34, 36],
    YEM: ["Iêmen", 15, 48], PSE: ["Palestina/Gaza", 31.5, 34.5], EGY: ["Egito", 26, 30], NGA: ["Nigéria", 9, 8], ZAF: ["África do Sul", -29, 24],
    ETH: ["Etiópia", 9, 40], KEN: ["Quênia", 0, 38], SDN: ["Sudão", 15, 30], COD: ["Congo (RDC)", -3, 23], LBY: ["Líbia", 27, 17],
    SOM: ["Somália", 5, 46], AUS: ["Austrália", -25, 134], NZL: ["Nova Zelândia", -41, 174] };
  P.COUNTRIES = C;

  P.worldMap = function (clusters, onPick) {
    const W = 720, H = 360, X = (lon) => (lon + 180) * 2, Y = (lat) => (90 - lat) * 2, S = P.svg;
    const agg = {};
    for (const c of clusters) for (const iso of c.countries_mentioned || []) {
      if (!C[iso]) continue;
      const a = (agg[iso] = agg[iso] || { iso, n: 0, rel: 0, list: [] });
      a.n++; a.rel += c.relevance; a.list.push(c);
    }
    const svg = S("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart map", role: "img", "aria-label": "mapa mundial de países citados" });
    for (let lon = -180; lon <= 180; lon += 30) svg.appendChild(S("line", { x1: X(lon), x2: X(lon), y1: 0, y2: H, class: "grid" }));
    for (let lat = -90; lat <= 90; lat += 30) svg.appendChild(S("line", { x1: 0, x2: W, y1: Y(lat), y2: Y(lat), class: lat === 0 ? "grid eq" : "grid" }));
    const world = window.PSY_WORLD;
    const tone = (a) => { const hue = 190 - Math.min(1, a.rel / a.n) * 150; return { fill: `hsl(${hue},85%,55%)`, stroke: `hsl(${hue},90%,68%)` }; };
    const pick = (a) => onPick && onPick(a.iso, C[a.iso][0], a.list);
    if (world) {
      svg.appendChild(S("path", { d: world.land, class: "land" }));
      for (const iso of Object.keys(world.countries)) {
        const a = agg[iso], t = a ? tone(a) : null;
        const el = S("path", { d: world.countries[iso], class: "ctry" + (a ? " hot" : ""), "data-iso": iso,
          fill: a ? t.fill : null, "fill-opacity": a ? Math.min(0.75, 0.3 + a.n * 0.1) : null, stroke: a ? t.stroke : null },
          S("title", null, a ? `${C[iso][0]}: ${a.n} agrupamento(s), relevância média ${P.num(a.rel / a.n)}` : `${(C[iso] || [iso])[0]}: sem agrupamentos recentes`));
        if (a) { el.addEventListener("click", () => pick(a)); el.setAttribute("tabindex", "0"); el.addEventListener("keydown", (e) => { if (e.key === "Enter") pick(a); }); }
        svg.appendChild(el);
      }
    }
    const items = Object.values(agg).sort((a, b) => b.n - a.n);
    items.forEach((a, i) => {
      const cx = X(C[a.iso][2]), cy = Y(C[a.iso][1]), t = tone(a), r = 2.5 + Math.sqrt(a.n) * 1.6;
      if (i < 8) svg.appendChild(S("circle", { cx, cy, r, class: "ring", fill: "none", stroke: t.stroke }));
      const dot = S("circle", { cx, cy, r, fill: t.fill, "fill-opacity": 0.9, class: "bubble", tabindex: 0 },
        S("title", null, `${C[a.iso][0]}: ${a.n} agrupamento(s), relevância média ${P.num(a.rel / a.n)}`));
      dot.addEventListener("click", () => pick(a));
      dot.addEventListener("keydown", (e) => { if (e.key === "Enter") pick(a); });
      svg.appendChild(dot);
    });
    svg.appendChild(S("rect", { x: 0, y: 0, width: 3, height: H, class: "scan" }));
    if (!items.length) svg.appendChild(S("text", { x: W / 2, y: H / 2, class: "tick", "text-anchor": "middle" }, "Sem países detectados nos agrupamentos recentes"));
    return svg;
  };
})(window.PSY);