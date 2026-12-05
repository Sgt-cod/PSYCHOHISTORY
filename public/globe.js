"use strict";
/* Globo holográfico interativo (Canvas 2D, projeção ortográfica, sem bibliotecas).
   Arrastar gira o globo; tocar num continente dá zoom e revela os pontos (países citados nas notícias recentes). */
(function (P) {
  const h = P.h, RAD = Math.PI / 180, TAU = Math.PI * 2;
  const G = window.PSY_GLOBE || { countries: {}, meta: {} };
  const CONT = {
    north_america: { label: "América do Norte", lon: -100, lat: 45, zoom: 1.9 }, south_america: { label: "América do Sul", lon: -60, lat: -18, zoom: 2.1 },
    europe: { label: "Europa", lon: 15, lat: 52, zoom: 3.2 }, africa: { label: "África", lon: 20, lat: 3, zoom: 1.9 },
    asia: { label: "Ásia", lon: 90, lat: 35, zoom: 1.7 }, oceania: { label: "Oceania", lon: 140, lat: -25, zoom: 2.4 } };
  const GEO = {};
  for (const iso of Object.keys(G.countries)) GEO[iso] = G.countries[iso].map((a) => {
    const r = [[a[0] / 10, a[1] / 10]]; let x = a[0], y = a[1];
    for (let i = 2; i < a.length; i += 2) { x += a[i]; y += a[i + 1]; r.push([x / 10, y / 10]); }
    return r; });
  const inRing = (ring, lon, lat) => { let c = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) { const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if ((yi > lat) !== (yj > lat) && lon < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) c = !c; }
    return c; };
  const countryAt = (lon, lat) => { for (const iso of Object.keys(GEO)) for (const r of GEO[iso]) if (inRing(r, lon, lat)) return iso; return null; };
  const ease = (t) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  function proj(v, lon, lat) {
    const f = lat * RAD, dl = (lon - v.lam) * RAD, cf = Math.cos(f);
    return [cf * Math.sin(dl), v.cp * Math.sin(f) - v.sp * cf * Math.cos(dl), v.sp * Math.sin(f) + v.cp * cf * Math.cos(dl)];
  }
  function addRing(ctx, v, ring, arcs) {
    const n = ring.length, pts = new Array(n); let nv = 0;
    for (let i = 0; i < n; i++) { pts[i] = proj(v, ring[i][0], ring[i][1]); if (pts[i][2] > 0) nv++; }
    if (!nv) return;
    const S = (q) => [v.cx + v.R * q[0], v.cy - v.R * q[1]];
    if (nv === n) { ctx.moveTo(...S(pts[0])); for (let i = 1; i < n; i++) ctx.lineTo(...S(pts[i])); ctx.closePath(); return; }
    const cross = (a, b) => { const t = a[2] / (a[2] - b[2]), x = a[0] + t * (b[0] - a[0]), y = a[1] + t * (b[1] - a[1]), d = Math.hypot(x, y) || 1; return [x / d, y / d, 0]; };
    const flush = (run) => {
      ctx.moveTo(...S(run[0])); for (let i = 1; i < run.length; i++) ctx.lineTo(...S(run[i]));
      if (arcs) { const L = run[run.length - 1], F = run[0], a1 = Math.atan2(-L[1], L[0]), a2 = Math.atan2(-F[1], F[0]); ctx.arc(v.cx, v.cy, v.R, a1, a2, ((a2 - a1 + 3 * Math.PI) % TAU) - Math.PI < 0); ctx.closePath(); }
    };
    let s = 0; while (pts[s][2] > 0) s++;
    let run = null;
    for (let k = 0; k < n; k++) {
      const a = pts[(s + k) % n], b = pts[(s + k + 1) % n], av = a[2] > 0, bv = b[2] > 0;
      if (!av && bv) run = [cross(a, b), b]; else if (av && bv) run.push(b); else if (av && !bv) { run.push(cross(a, b)); flush(run); run = null; }
    }
  }

  P.globe = function (clusters, onPick) {
    const canvas = document.createElement("canvas"), ctx = canvas.getContext ? canvas.getContext("2d") : null;
    if (!ctx || !Object.keys(GEO).length) return P.empty("globo indisponível neste navegador (Canvas) ou sem dados geográficos.");
    const agg = {};
    for (const c of clusters) for (const iso of c.countries_mentioned || []) {
      if (!G.meta[iso]) continue;
      const a = (agg[iso] = agg[iso] || { iso, n: 0, rel: 0, list: [] }); a.n++; a.rel += c.relevance; a.list.push(c);
    }
    const reduce = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const S = { lam: -50, phi: 15, zoom: 1, mode: "globe", anim: null, drag: null, vel: 0, last: Date.now(), dots: [], W: 0, H: 0, dpr: 1 };
    const hud = h("div", { class: "globe-hud" }), chips = h("div", { class: "chips" });
    const wrap = h("div", { class: "globe-wrap" }, hud, canvas, chips);
    const setHud = () => { while (hud.firstChild) hud.removeChild(hud.firstChild);
      hud.appendChild(document.createTextNode(S.mode === "globe" ? "Arraste para girar · toque em um continente" : CONT[S.mode].label + " · toque num ponto ou país · toque no oceano para voltar")); };
    const drawChips = () => { while (chips.firstChild) chips.removeChild(chips.firstChild);
      chips.appendChild(h("button", { class: "tab" + (S.mode === "globe" ? " on" : ""), onclick: () => zoomTo("globe") }, "Globo"));
      for (const k of Object.keys(CONT)) chips.appendChild(h("button", { class: "tab" + (S.mode === k ? " on" : ""), onclick: () => zoomTo(k) }, CONT[k].label)); };
    function zoomTo(mode) {
      const t = mode === "globe" ? { lam: S.lam, phi: 15, zoom: 1 } : { lam: CONT[mode].lon, phi: CONT[mode].lat, zoom: CONT[mode].zoom };
      S.anim = { t0: Date.now(), dur: reduce ? 1 : 750, from: { lam: S.lam, phi: S.phi, zoom: S.zoom }, to: t }; S.mode = mode; S.last = Date.now(); setHud(); drawChips();
    }
    function resize() {
      const w = canvas.clientWidth || wrap.clientWidth || 360, dpr = Math.min(2, window.devicePixelRatio || 1), hgt = Math.round(Math.min(560, Math.max(360, w * 1.1)));
      if (w !== S.W || hgt !== S.H || dpr !== S.dpr) { S.W = w; S.H = hgt; S.dpr = dpr; canvas.width = Math.round(w * dpr); canvas.height = Math.round(hgt * dpr); canvas.style.height = hgt + "px"; }
    }
    function view(now) {
      const zf = clamp(S.zoom - 1, 0, 1), R0 = Math.min(S.W * 0.4, S.H * 0.33), float = reduce ? 0 : Math.sin(now / 1500) * 3;
      return { cx: S.W / 2, cy: S.H * (0.42 + 0.08 * zf) + float * (1 - zf), R: R0 * S.zoom, R0, lam: S.lam, sp: Math.sin(S.phi * RAD), cp: Math.cos(S.phi * RAD), zf };
    }
    const tone = (a) => { const hue = 190 - Math.min(1, a.rel / a.n) * 150; return `hsl(${hue},85%,58%)`; };

    function frame() {
      if (!canvas.isConnected && S.started) return;      // página trocada: encerra o laço
      S.started = true;
      const now = Date.now(), dt = Math.min(0.05, (now - S.last) / 1000); S.last = now;
      resize();
      if (S.anim) { const t = clamp((now - S.anim.t0) / S.anim.dur, 0, 1), e = ease(t), a = S.anim, dl = ((a.to.lam - a.from.lam + 540) % 360) - 180;
        S.lam = a.from.lam + dl * e; S.phi = a.from.phi + (a.to.phi - a.from.phi) * e; S.zoom = a.from.zoom + (a.to.zoom - a.from.zoom) * e; if (t >= 1) S.anim = null; }
      else if (S.drag) { /* controlado pelo ponteiro */ }
      else { if (Math.abs(S.vel) > 0.01) { S.lam += S.vel * dt; S.vel *= 0.94; } else if (S.mode === "globe" && !reduce && now - S.idle > 2500) S.lam += 6 * dt; }
      S.lam = ((S.lam + 540) % 360) - 180;
      const v = view(now), W = S.W, H = S.H, dp = S.dpr, deco = 1 - clamp((S.zoom - 1) / 0.5, 0, 1), dotsA = clamp((S.zoom - 1.25) / 0.5, 0, 1);
      ctx.setTransform(dp, 0, 0, dp, 0, 0); ctx.clearRect(0, 0, W, H);
      const R = v.R, cx = v.cx, cy = v.cy;
      if (deco > 0.01) {                                   // plataforma e feixes
        ctx.save(); ctx.globalAlpha = deco; const py = cy + v.R0 * 1.22;
        for (let i = 0; i < 6; i++) { ctx.beginPath(); ctx.ellipse(cx, py, v.R0 * (0.5 + i * 0.17), v.R0 * (0.1 + i * 0.035), 0, 0, TAU); ctx.strokeStyle = `rgba(34,211,238,${0.55 - i * 0.07})`; ctx.lineWidth = 1.2; ctx.stroke(); }
        const g = ctx.createRadialGradient(cx, py, 2, cx, py, v.R0 * 0.55); g.addColorStop(0, "rgba(180,245,255,.95)"); g.addColorStop(1, "rgba(34,211,238,0)");
        ctx.fillStyle = g; ctx.beginPath(); ctx.ellipse(cx, py, v.R0 * 0.55, v.R0 * 0.12, 0, 0, TAU); ctx.fill();
        for (const dx of [-0.5, 0, 0.5]) { const bx = cx + dx * v.R0, lg = ctx.createLinearGradient(0, cy + v.R0 * 0.8, 0, py); lg.addColorStop(0, "rgba(34,211,238,0)"); lg.addColorStop(1, "rgba(34,211,238,.55)");
          ctx.fillStyle = lg; ctx.fillRect(bx - v.R0 * 0.03, cy + v.R0 * 0.8, v.R0 * 0.06, py - cy - v.R0 * 0.8); }
        for (const [rx, ry, rot] of [[1.38, 0.3, -0.35], [1.24, 0.2, 0.2]]) { ctx.beginPath(); ctx.ellipse(cx, cy, R * rx, R * ry, rot, Math.PI, TAU); ctx.strokeStyle = "rgba(34,211,238,.35)"; ctx.lineWidth = 1.4; ctx.stroke(); }
        ctx.restore();
      }
      const sg = ctx.createRadialGradient(cx - R * 0.3, cy - R * 0.35, R * 0.1, cx, cy, R);          // esfera
      sg.addColorStop(0, "rgba(14,70,110,.55)"); sg.addColorStop(1, "rgba(2,12,26,.92)");
      ctx.beginPath(); ctx.arc(cx, cy, R, 0, TAU); ctx.fillStyle = sg; ctx.fill();
      ctx.save(); ctx.beginPath(); ctx.arc(cx, cy, R, 0, TAU); ctx.clip();
      ctx.strokeStyle = "rgba(34,211,238,.13)"; ctx.lineWidth = 0.6; ctx.beginPath();     // grade
      for (let lon = -180; lon < 180; lon += 30) { let up = false; for (let lat = -90; lat <= 90; lat += 6) { const q = proj(v, lon, lat); if (q[2] > 0) { const X = cx + R * q[0], Y = cy - R * q[1]; up ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); up = true; } else up = false; } }
      for (let lat = -60; lat <= 60; lat += 30) { let up = false; for (let lon = -180; lon <= 180; lon += 6) { const q = proj(v, lon, lat); if (q[2] > 0) { const X = cx + R * q[0], Y = cy - R * q[1]; up ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); up = true; } else up = false; } }
      ctx.stroke();
      const sel = S.mode !== "globe" ? S.mode : null, isos = Object.keys(GEO), inSel = (iso) => sel && G.meta[iso] && G.meta[iso][3] === sel;
      ctx.beginPath(); for (const iso of isos) if (!inSel(iso)) for (const r of GEO[iso]) addRing(ctx, v, r, true);
      ctx.fillStyle = sel ? "rgba(8,40,68,.55)" : "rgba(12,62,100,.55)"; ctx.fill();
      ctx.beginPath(); for (const iso of isos) if (inSel(iso)) for (const r of GEO[iso]) addRing(ctx, v, r, true);
      ctx.fillStyle = "rgba(18,110,160,.6)"; ctx.fill();
      for (const iso of isos) { const a = agg[iso]; if (!a || !inSel(iso) || dotsA < 0.05) continue;  // países com notícias, só no zoom
        ctx.beginPath(); for (const r of GEO[iso]) addRing(ctx, v, r, true); ctx.fillStyle = tone(a).replace("hsl", "hsla").replace(")", `,${0.4 * dotsA})`); ctx.fill(); }
      ctx.shadowColor = "#22d3ee"; ctx.shadowBlur = 6; ctx.strokeStyle = sel ? "rgba(34,211,238,.45)" : "rgba(34,211,238,.8)"; ctx.lineWidth = 0.9;
      ctx.beginPath(); for (const iso of isos) if (!inSel(iso)) for (const r of GEO[iso]) addRing(ctx, v, r, false); ctx.stroke();
      ctx.strokeStyle = "rgba(120,235,255,.95)"; ctx.lineWidth = 1.3; ctx.beginPath(); for (const iso of isos) if (inSel(iso)) for (const r of GEO[iso]) addRing(ctx, v, r, false); ctx.stroke();
      ctx.restore();
      ctx.save(); const rim = ctx.createRadialGradient(cx, cy, R * 0.9, cx, cy, R * 1.08); rim.addColorStop(0, "rgba(34,211,238,0)"); rim.addColorStop(0.55, "rgba(34,211,238,.45)"); rim.addColorStop(1, "rgba(34,211,238,0)");
      ctx.fillStyle = rim; ctx.beginPath(); ctx.arc(cx, cy, R * 1.08, 0, TAU); ctx.fill(); ctx.restore();
      if (deco > 0.01) { ctx.save(); ctx.globalAlpha = deco; for (const [rx, ry, rot] of [[1.38, 0.3, -0.35], [1.24, 0.2, 0.2]]) { ctx.beginPath(); ctx.ellipse(cx, cy, R * rx, R * ry, rot, 0, Math.PI); ctx.strokeStyle = "rgba(120,235,255,.85)"; ctx.lineWidth = 1.8; ctx.shadowColor = "#22d3ee"; ctx.shadowBlur = 8; ctx.stroke(); } ctx.restore(); }
      S.dots = [];
      if (sel && dotsA > 0.02) {
        const items = Object.values(agg).filter((a) => G.meta[a.iso][3] === sel).sort((x, y) => y.n - x.n);
        items.forEach((a, i) => { const m = G.meta[a.iso], q = proj(v, m[2], m[1]); if (q[2] < 0.05) return;
          const X = cx + R * q[0], Y = cy - R * q[1], r = 3.5 + Math.sqrt(a.n) * 2.2, col = tone(a), ph = reduce ? 0.5 : ((now / 1400 + i * 0.17) % 1);
          ctx.save(); ctx.globalAlpha = dotsA; ctx.shadowColor = col; ctx.shadowBlur = 12; ctx.fillStyle = col; ctx.beginPath(); ctx.arc(X, Y, r, 0, TAU); ctx.fill();
          ctx.shadowBlur = 0; ctx.strokeStyle = col; ctx.globalAlpha = dotsA * (1 - ph) * 0.7; ctx.beginPath(); ctx.arc(X, Y, r * (1 + ph * 2.4), 0, TAU); ctx.stroke();
          if (i < 9) { ctx.globalAlpha = dotsA; ctx.fillStyle = "#dff6ff"; ctx.font = "11px ui-monospace,Menlo,monospace"; ctx.fillText(m[0], X + r + 4, Y + 4); }
          ctx.restore(); S.dots.push({ iso: a.iso, x: X, y: Y, r: r + 9, a }); });
      }
      requestAnimationFrame(frame);
    }
    function lonLatAt(px, py) {
      const v = view(Date.now()), x = (px - v.cx) / v.R, y = -(py - v.cy) / v.R, rho = Math.hypot(x, y);
      if (rho > 1) return null;
      const c = Math.asin(rho), f0 = S.phi * RAD, lat = rho === 0 ? f0 : Math.asin(Math.cos(c) * Math.sin(f0) + (y * Math.sin(c) * Math.cos(f0)) / rho);
      const lon = S.lam * RAD + Math.atan2(x * Math.sin(c), rho * Math.cos(f0) * Math.cos(c) - y * Math.sin(f0) * Math.sin(c));
      return [((lon / RAD + 540) % 360) - 180, lat / RAD];
    }
    function tap(px, py) {
      for (const d of S.dots) if (Math.hypot(px - d.x, py - d.y) <= d.r) { onPick && onPick(d.iso, G.meta[d.iso][0], d.a.list.slice()); return "dot:" + d.iso; }
      const ll = lonLatAt(px, py), iso = ll ? countryAt(ll[0], ll[1]) : null, cont = iso && G.meta[iso] ? G.meta[iso][3] : null;
      if (cont && CONT[cont]) {
        if (S.mode !== cont) { zoomTo(cont); return "zoom:" + cont; }
        onPick && onPick(iso, G.meta[iso][0], agg[iso] ? agg[iso].list.slice() : []); return "country:" + iso;
      }
      if (S.mode !== "globe") { zoomTo("globe"); return "back"; }
      return "none";
    }
    const pos = (e) => { const b = canvas.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
    S.idle = Date.now();
    canvas.addEventListener("pointerdown", (e) => { const [x, y] = pos(e); S.drag = { x, y, sx: x, sy: y, t: Date.now() }; S.vel = 0; S.idle = Date.now(); S.anim = null; try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* ok */ } });
    canvas.addEventListener("pointermove", (e) => { if (!S.drag) return; const [x, y] = pos(e), v = view(Date.now()), k = 1 / (v.R * RAD);
      const dl = (x - S.drag.x) * k, dp = (y - S.drag.y) * k; S.lam -= dl; S.phi = clamp(S.phi + dp, -65, 65); S.vel = (-dl * 60) * 0.5; S.drag.x = x; S.drag.y = y; S.idle = Date.now(); });
    const up = (e) => { if (!S.drag) return; const [x, y] = pos(e), moved = Math.hypot(x - S.drag.sx, y - S.drag.sy), quick = Date.now() - S.drag.t < 500; S.drag = null; S.idle = Date.now(); if (moved < 7 && quick) { S.vel = 0; tap(x, y); } };
    canvas.addEventListener("pointerup", up); canvas.addEventListener("pointercancel", () => { S.drag = null; });
    canvas.style.touchAction = "pan-y"; canvas.style.width = "100%"; canvas.style.cursor = "grab";
    setHud(); drawChips();
    wrap._psy = { zoomTo, tap, state: S, lonLatAt, countryAt };
    requestAnimationFrame(frame);
    return wrap;
  };
})(window.PSY);