"use strict";
/* Roteador e inicialização do Command Center. */
(function (P) {
  const h = P.h;
  const NAV = [["overview", "◉", "Global Overview"], ["trends", "∿", "Global Trends"], ["predictions", "◈", "Predictions"], ["markets", "⬡", "Prediction Markets"], ["scenarios", "◇", "Future Scenarios"],
    ["risk", "△", "Risk Monitor"], ["accuracy", "◎", "Accuracy"], ["memory", "▤", "Civilization Memory"], ["log", "≡", "System Log"]];
  const clear = (el) => { while (el.firstChild) el.removeChild(el.firstChild); };
  const current = () => { const id = (location.hash || "").replace(/^#\/?/, ""); return P.pages[id] ? id : "overview"; };

  function renderNav(active) {
    const nav = document.getElementById("nav-items");
    clear(nav);
    for (const [id, icon, label] of NAV) nav.appendChild(h("button", { class: "nav-link" + (id === active ? " on" : ""), onclick: () => { location.hash = "#/" + id; document.body.classList.remove("nav-open"); } },
      h("span", { class: "ico" }, icon), label));
  }
  function renderPage() {
    const id = current(), main = document.getElementById("view"), title = document.getElementById("page-title");
    renderNav(id); clear(main);
    title.textContent = P.pages[id].title;
    try { main.appendChild(P.pages[id].render()); }
    catch (e) { main.appendChild(h("div", { class: "empty" }, "Erro ao renderizar esta página: " + String(e && e.message ? e.message : e))); console.error(e); }
    window.scrollTo(0, 0);
  }
  async function refresh() {
    const st = document.getElementById("status-dot");
    st.className = "dot busy";
    await P.load();
    const ws = P.data.world_state;
    document.getElementById("last-update").textContent = ws && ws.last_update ? "Atualizado " + P.dt(ws.last_update) : "Aguardando dados";
    st.className = "dot " + (ws && ws.status === "observing" ? "ok" : "warn");
    renderPage();
  }
  window.addEventListener("hashchange", renderPage);
  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("menu-btn").addEventListener("click", () => document.body.classList.toggle("nav-open"));
    document.getElementById("refresh-btn").addEventListener("click", refresh);
    refresh();
  });
})(window.PSY);