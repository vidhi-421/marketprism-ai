import { noteText, label, pct, query, forecastRows, explain } from "./model.js";
import { RiskGuidancePanel } from "./risk.js";
import { PlanningGuide } from "./planning.js";
import { Dashboard } from "./dashboard.js";
const el = (id) => document.getElementById(id);
const form = (id) => /** @type {HTMLFormElement} */ (el(id));
const values = (id) => Object.fromEntries(new FormData(form(id)));
const button = (id) => /** @type {HTMLButtonElement} */ (el(id));
const root =
  ["localhost", "127.0.0.1"].includes(location.hostname) &&
  location.port === "3000"
    ? "http://" + location.hostname + ":8000"
    : "";
let token = "",
  notes = false,
  ranked = false,
  offset = 0,
  run = 0,
  selection = 0,
  current,
  chat = 0;
const size = 12;
const dashboard = Dashboard(api, choose);
async function api(path, body) {
  /** @type {Record<string,string>} */
  const headers = {};
  if (token) headers.Authorization = "Bearer " + token;
  if (body) headers["Content-Type"] = "application/json";
  if (
    notes &&
    /^(chat\/research|planning\/assessment|mutual-funds(?:\/[^?]+)?|securities\/[^/]+\/(analysis|risk-guidance))(?:\?|$)/.test(
      path,
    )
  )
    path += (path.includes("?") ? "&" : "?") + "explain=true";
  const res = await fetch(root + "/v1/" + path, {
    headers,
    method: body ? "POST" : "GET",
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
    redirect: "error",
  });
  if (!res.ok) throw Error("Unavailable · HTTP " + res.status);
  return res.json();
}
function add(parent, tag, text) {
  const node = document.createElement(tag);
  node.textContent = text ?? "";
  parent.append(node);
  return node;
}
function table(parent, headers, rows) {
  const t = add(parent, "table"),
    head = add(t, "tr");
  headers.forEach((x) => add(head, "th", x));
  for (const row of rows) {
    const tr = add(t, "tr");
    row.forEach((x) => add(tr, "td", x ?? "—"));
  }
}
const guide = PlanningGuide(el("guide"), api, () => {
  el("risk").replaceChildren();
  if (current && !guide.active())
    RiskGuidancePanel(
      el("risk"),
      api,
      current.isin,
      current.exchange,
      current.date,
    );
});
function choose(item) {
  if (!token) {
    clearDetail();
    dashboard.show(item);
    RiskGuidancePanel(el("risk"), api, item.isin, item.exchange);
    el("detail").textContent =
      "DEMO · No exchange analysis for synthetic listings.";
  } else {
    current = item;
    detail();
  }
  el("stock").scrollIntoView({ block: "start" });
}
function clearDetail() {
  selection++;
  el("risk").replaceChildren();
  el("detail").textContent = "Choose a listing for research.";
  el("alert").hidden = el("replay").hidden = true;
  el("filings").replaceChildren();
  el("cross").textContent = "";
}
async function load(reset = true) {
  const id = ++run;
  current = undefined;
  guide.choose(null);
  dashboard.reset();
  clearDetail();
  if (reset) offset = 0;
  el("list").replaceChildren();
  button("prev").disabled = button("next").disabled = true;
  el("rank").setAttribute("aria-pressed", String(ranked));
  el("all").setAttribute("aria-pressed", String(!ranked));
  if (!token && ranked) {
    el("feed").textContent = "DEMO";
    el("status").textContent =
      "Connect to the private archive to scan. DEMO has no verified setups.";
    return;
  }
  el("status").textContent = "Scanning…";
  try {
    const filters = values("search");
    const params = query({
      ...filters,
      source: ranked ? null : token ? "archive" : "demo",
      limit: size,
      offset,
    });
    const data = await api((ranked ? "desk/scanner?" : "securities?") + params);
    if (id !== run) return;
    el("status").textContent = label(data) + " · " + data.total + " results";
    const items = data.results || data.securities;
    dashboard.populate(data, items, filters.exchange, Boolean(token));
    if (!items.length) add(el("list"), "p", "No matching results.");
    for (const item of items) {
      const line = add(el("list"), "div");
      line.className = "row";
      const name = add(line, "div", item.name);
      add(name, "span", item.isin + " · " + (item.sector || "Unclassified"));
      if (ranked)
        add(
          name,
          "span",
          item.exchange +
            " · " +
            item.trend +
            " · " +
            pct(item.confidence) +
            " confidence · " +
            item.source_timestamp,
        );
      for (const [ex, symbol] of Object.entries(item.listings)) {
        if (filters.exchange && ex !== filters.exchange) continue;
        const button = add(line, "button", ex + " " + symbol);
        button.onclick = () =>
          choose({
            ...item,
            exchange: ex,
            symbol,
            sourceType: token ? "archive" : "demo",
          });
      }
    }
    button("prev").disabled = !offset;
    button("next").disabled = offset + size >= data.total;
  } catch {
    if (id === run) {
      el("feed").textContent = "UNAVAILABLE";
      el("status").textContent =
        "UNAVAILABLE · Check private access and archive configuration.";
    }
  }
}
async function detail(date) {
  clearDetail();
  current.date = date;
  dashboard.show(current, date);
  guide.choose(current);
  const id = selection,
    panel = el("detail"),
    { isin, exchange, name } = current;
  panel.textContent = "Loading…";
  const prefix = "desk/" + isin + "/";
  if (!guide.active()) RiskGuidancePanel(el("risk"), api, isin, exchange, date);
  el("replay").hidden = false;
  if (!date) {
    el("alert").hidden = false;
    for (const kind of ["news", "action", "fundamentals"]) {
      const part = add(el("filings"), "div");
      add(part, "h3", kind);
      api(prefix + "disclosures?" + query({ exchange, kind }))
        .then((d) => {
          add(part, "p", label(d));
          for (const x of d.items.slice(0, 5)) {
            add(
              part,
              "p",
              x.source_timestamp +
                " · " +
                (x.headline ||
                  [
                    x.period_end,
                    x.period,
                    x.basis,
                    "Revenue ₹" + x.revenue_inr,
                    "Net income ₹" + x.net_income_inr,
                    "Margin " + x.net_margin_percent + "%",
                    "EPS " + (x.eps_inr ?? "—"),
                  ].join(" · ")),
            );
          }
        })
        .catch(() => add(part, "p", "Unavailable"));
    }
  }
  try {
    const d = await api(
      (date ? prefix + "backtest" : "securities/" + isin + "/analysis") +
        "?" +
        query({ exchange, as_of: date }),
    );
    if (id !== selection) return;
    dashboard.analysis(d);
    panel.replaceChildren();
    add(panel, "h2", name + (date ? " · Historical replay" : ""));
    add(panel, "p", label(d) + noteText(d));
    if (!date) {
      const box = add(panel, "details");
      add(box, "summary", "Historical model comparison");
      const state = add(box, "p", "Loading historical evidence…");
      api(
        "securities/" +
          encodeURIComponent(isin) +
          "/models?" +
          query({ exchange }),
      )
        .then((m) => {
          if (id !== selection) return;
          state.textContent = label(m) + (m.version ? " · " + m.version : "");
          if (!m.models) {
            state.textContent += " · Insufficient evidence";
            return;
          }
          table(
            box,
            [
              "Horizon",
              "Model",
              "Up probability",
              "Confidence",
              "Uncertainty",
              "Expected return",
              "Downside",
              "90% interval",
              "Evidence",
            ],
            Object.entries(m.models).map(([h, r]) => [
              h,
              r.selected,
              r.abstained ? "—" : pct(r.probability_up),
              r.abstained ? "—" : pct(r.confidence),
              r.abstained ? "—" : pct(r.uncertainty),
              r.abstained ? "—" : pct(r.expected_return),
              r.abstained ? "—" : pct(r.downside),
              r.abstained ? "—" : r.interval90.map(pct).join(" to "),
              r.abstained
                ? "Insufficient evidence · " + r.reasons.join(", ")
                : r.evidence,
            ]),
          );
          for (const [h, r] of Object.entries(m.models)) {
            if (!r.holdout) continue;
            add(box, "h3", h + " · Holdout results");
            table(
              box,
              ["Model", "Samples", "Accuracy", "Brier", "Coverage"],
              Object.entries(r.holdout).map(([name, s]) => [
                name,
                s.n,
                pct(s.accuracy),
                s.brier.toFixed(4),
                pct(s.coverage),
              ]),
            );
          }
        })
        .catch(() => (state.textContent = "Historical models unavailable."));
    }
    if (!d.indicators) return;
    if (d.rolling) {
      const stats = add(panel, "details");
      add(stats, "summary", "Moving averages and historical risk");
      const t = d.rolling;
      table(
        stats,
        [
          "SMA 20",
          "EMA 20",
          "Bollinger range",
          "20-session return",
          "Daily volatility",
          "50-session drawdown",
        ],
        [
          [
            t.sma20.toFixed(2),
            t.ema20.toFixed(2),
            t.bollinger_lower.toFixed(2) + " – " + t.bollinger_upper.toFixed(2),
            pct(t.momentum20),
            pct(t.volatility20),
            pct(t.maximum_drawdown50),
          ],
        ],
      );
    }
    add(
      panel,
      "h3",
      d.trend +
        " · Close ₹" +
        d.last_close +
        " · " +
        d.sample_size +
        " sessions",
    );
    add(
      panel,
      "p",
      "Support " +
        d.support_zone.map((n) => n.toFixed(2)).join(" – ") +
        "  /  Resistance " +
        d.resistance_zone.map((n) => n.toFixed(2)).join(" – "),
    );
    const m = d.indicators;
    table(
      panel,
      ["RSI", "MACD", "ATR", "VWAP proxy", "Volume ratio"],
      [
        [m.rsi14, m.macd, m.atr14, m.vwap20_typical, m.volume_ratio].map((n) =>
          n?.toFixed(2),
        ),
      ],
    );
    add(panel, "h3", "Candle patterns");
    add(
      panel,
      "p",
      d.patterns.map(explain).join(" ") || "No matching pattern.",
    );
    add(panel, "h3", "Walk-forward results");
    table(
      panel,
      [
        "Horizon",
        "Direction",
        "Confidence",
        "Uncertainty",
        "Correct",
        "Accuracy",
      ],
      forecastRows(d),
    );
    add(
      panel,
      "p",
      "Scores describe historical matches. Uncertainty is the complement of confidence.",
    );
    if (date)
      for (const [h, f] of Object.entries(d.forecasts)) {
        const box = add(panel, "details");
        add(box, "summary", h + " · " + f.history.length + " matured calls");
        table(
          box,
          ["Origin", "Close", "Direction", "Observed", "Close"],
          f.history.map((x) => [
            x.origin,
            x.origin_close,
            x.direction,
            x.target,
            x.observed_close,
          ]),
        );
      }
  } catch {
    if (id === selection)
      panel.textContent = "UNAVAILABLE · No verified analysis for this window.";
  }
}
el("access").onsubmit = async (e) => {
  e.preventDefault();
  const input = /** @type {HTMLInputElement} */ (el("token"));
  token = input.value.trim();
  notes = /** @type {HTMLInputElement} */ (el("notes")).checked;
  if (!token) return;
  /** @type {HTMLDialogElement} */ (el("auth")).close();
  el("signin").hidden = true;
  input.value = "";
  form("search").reset();
  el("disconnect").hidden = false;
  chat++;
  el("answer").textContent = "";
  ranked = true;
  const active = token;
  guide.connect(Boolean(token));
  load();
  try {
    const d = await api("desk/filters");
    if (active !== token) return;
    for (const key of ["sector", "industry", "market_cap", "liquidity"]) {
      const select = /** @type {HTMLSelectElement} */ (
        form("search").elements.namedItem(key)
      );
      select.replaceChildren(new Option("All " + key.replace("_", " "), ""));
      for (const v of d.filters[key]) select.add(new Option(v, v));
    }
  } catch {
    if (active === token)
      el("status").textContent = "Private classifications unavailable.";
  }
};
el("disconnect").onclick = () => location.reload();
el("search").onsubmit = (e) => {
  e.preventDefault();
  if (values("search").q) ranked = false;
  load();
  el("scanner").scrollIntoView({ block: "start" });
};
document
  .querySelectorAll('input[name="exchange"]')
  .forEach((input) => input.addEventListener("change", () => load()));
el("reload").onclick = () => load(false);
el("rank").onclick = () => {
  ranked = true;
  load();
};
el("all").onclick = () => {
  ranked = false;
  load();
};
el("prev").onclick = () => {
  offset -= size;
  load(false);
};
el("next").onclick = () => {
  offset += size;
  load(false);
};
el("reset").onclick = () => detail();
el("replay").onsubmit = (e) => {
  e.preventDefault();
  detail(values("replay").as_of);
};
el("alert").onsubmit = async (e) => {
  e.preventDefault();
  const id = selection;
  try {
    const d = await api(
      "desk/" +
        current.isin +
        "/alert?" +
        query({ exchange: current.exchange, ...values("alert") }),
    );
    if (id === selection)
      el("cross").textContent =
        label(d) +
        (d.abstained
          ? ""
          : " · " + (d.crossing || "No crossing") + " · ₹" + d.level);
  } catch {
    if (id === selection) el("cross").textContent = "Alert unavailable.";
  }
};
el("ask").onsubmit = async (e) => {
  e.preventDefault();
  const id = ++chat;
  el("answer").textContent = "Checking source…";
  try {
    const question = values("ask");
    const d = await api("chat/research", question);
    if (id === chat)
      el("answer").textContent =
        label(d) +
        " · " +
        d.answer +
        " " +
        d.delay_notice +
        noteText(d, String(question.locale));
  } catch {
    if (id === chat)
      el("answer").textContent = "Research unavailable or blocked.";
  }
};
load();
