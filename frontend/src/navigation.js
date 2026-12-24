import { svg } from "./chart.js";
const paths = {
  menu: "M3 5h18v14H3zM9 5v14",
  search: "M16 16l5 5M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  close: "M6 6l12 12M18 6 6 18",
  trend: "M2 18l7-8 5 4 8-10m-7 0h7v7",
  overview: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  tiles: "M3 3h10v18H3zM17 3h4v8h-4zM17 15h4v6h-4z",
  pie: "M10 3a9 9 0 1 0 11 11H10zM14 2v8h8a9 9 0 0 0-8-8Z",
  candle:
    "M5 4v4m0 7v4M3 8h4v7H3zM12 2v3m0 7v5M10 5h4v7h-4zM19 7v4m0 7v4M17 11h4v7h-4z",
  compass: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M16 8l-3 5-5 3 3-5Z",
  scan: "M3 8V3h5m8 0h5v5m0 8v5h-5M8 21H3v-5M2 12h20M8 8v8m4-10v12m4-10v8",
  building: "M2 21h20M5 21V4l10-2v19M15 8h5v13M9 7h2M9 11h2M9 15h2",
  compare: "M3 7h17m-4-4 4 4-4 4M21 17H4m4-4-4 4 4 4",
  wallet:
    "M20 9V6H4a2 2 0 0 1 0-4h13v4M2 4v14a2 2 0 0 0 2 2h16v-5M21 10h-6a2 2 0 0 0 0 5h6z",
  shield: "M12 2 3 6v5q0 7 9 11 9-4 9-11V6zM8 12l3 3 5-6",
  chat: "M4 3h16a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H9l-6 4V5a2 2 0 0 1 1-2ZM8 9h8m-8 4h5",
  user: "M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 8 0 1 1 16 0",
  refresh: "M21 4v6h-6M3 20v-6h6M4 8a9 9 0 0 1 17 2M3 14a9 9 0 0 0 17 2",
  moon: "M21 14A9 9 0 0 1 10 3a9.5 9.5 0 1 0 11 11Z",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1 1m14 14 1 1M4 20l1-1M19 5l1-1",
  layers: "M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
  impact: "M3 3v18h18M8 16v-6m5 6V5m5 11v-4",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2",
  bookmark: "M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1z",
};
export function icon(key) {
  const i = svg("svg", {
    class: "glyph " + key,
    viewBox: "0 0 24 24",
    "aria-hidden": "true",
  });
  i.append(svg("path", { d: paths[key] }));
  return i;
}
export function navigation() {
  const el = (id) => document.getElementById(id);
  document
    .querySelectorAll("[data-icon]")
    .forEach((n) => n.prepend(icon(n.getAttribute("data-icon"))));
  el("theme").append(icon("moon"), icon("sun"));
  const nav = el("nav"),
    side = el("sidebar"),
    toggle = el("menu");
  const sections = [
    ["Markets"],
    ["overview", "overview", "Market Overview"],
    ["stock", "candle", "Stock Research"],
    ["heatmap", "tiles", "Market Heatmap"],
    ["sectors", "pie", "Sector Intelligence"],
    ["Research"],
    ["lenses", "compass", "Research Horizons"],
    ["mlDashboard", "trend", "ML Forecast"],
    ["scanner", "scan", "AI Prediction Scanner"],
    ["comparison", "compare", "Company Comparison"],
    ["watchlist", "bookmark", "Watchlist"],
    ["company", "building", "Deep Company Research"],
    ["Planning"],
    ["funds", "layers", "Mutual Funds"],
    ["planning", "wallet", "Allocation Guide"],
    ["riskArea", "shield", "Risk & Guidance"],
    ["impactView", "impact", "Impact Simulator"],
    ["Assistant"],
    ["chat", "chat", "Research Chat"],
    ["system", "clock", "System Status"],
  ];
  for (const [id, key, text] of sections) {
    if (!key) {
      const group = document.createElement("small");
      group.textContent = id;
      nav.append(group);
      continue;
    }
    const link = document.createElement("a");
    link.href = "#" + id;
    link.title = text;
    link.setAttribute("aria-label", text);
    const label = document.createElement("span");
    label.textContent = text;
    link.append(icon(key), label);
    nav.append(link);
  }
  const mobile = matchMedia("(max-width: 1000px)");
  function set(open) {
    const overlay = mobile.matches && open;
    document.body.classList.toggle("collapsed", !open);
    toggle.setAttribute("aria-expanded", String(open));
    el("scrim").hidden = !overlay;
    el("workspace").inert = overlay;
    side.inert = mobile.matches && !open;
    if (overlay) nav.querySelector("a")?.focus();
  }
  function reset() {
    set(!mobile.matches);
  }
  reset();
  mobile.addEventListener("change", reset);
  toggle.onclick = () => set(toggle.getAttribute("aria-expanded") !== "true");
  const close = () => {
    set(false);
    toggle.focus();
  };
  el("scrim").onclick = close;
  el("navClose").onclick = close;
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !el("scrim").hidden) close();
  });
  nav.onclick = (e) => {
    const link = e.target instanceof Element ? e.target.closest("a") : null;
    if (!link) return;
    if (mobile.matches) close();
    let target = el(link.hash.slice(1));
    const destination =
      link.hash === "#fundView"
        ? document.querySelector("#guide .tabs")
        : link.hash === "#impactView"
          ? document.querySelector(
              "#guide .monthly-impact, #risk form:not([hidden])",
            )
          : null;
    if (destination instanceof HTMLElement) {
      e.preventDefault();
      if (destination instanceof HTMLDetailsElement) destination.open = true;
      history.pushState(null, "", link.hash);
      active();
      target = destination;
      target.scrollIntoView();
    }
    if (target) {
      target.tabIndex = -1;
      target.focus({ preventScroll: true });
    }
  };
  function active() {
    for (const link of nav.querySelectorAll("a")) {
      if (link.hash === (location.hash || "#overview"))
        link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
  }
  active();
  window.addEventListener("hashchange", active);
  const dialog = /** @type {HTMLDialogElement} */ (el("auth"));
  el("signin").onclick = () => dialog.showModal();
  el("cancel").onclick = () => dialog.close();
  dialog.onclose = () => {
    /** @type {HTMLFormElement} */ (el("access")).reset();
  };
  for (const id of ["basic", "advanced"])
    el(id).onclick = () => {
      document.body.classList.toggle("advanced", id === "advanced");
      for (const other of ["basic", "advanced"])
        el(other).setAttribute("aria-pressed", String(other === id));
    };
}
