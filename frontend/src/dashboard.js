import {
  change,
  color,
  percent,
  plotChart,
  plotComparison,
  svg,
  verifiedBars,
  windowSummary,
} from "./chart.js";
import { pct, query, setBadge, trendBadge } from "./model.js";
import { portfolio } from "./analyzer.js";
import { rupees } from "./risk.js";
import { icon, navigation } from "./navigation.js";
const el = (id) => document.getElementById(id);
function node(tag, text = "", cls = "") {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  return n;
}
function optionGroup(id, update) {
  const controls = el(id).querySelectorAll("button");
  for (const b of controls)
    b.onclick = () => {
      for (const other of controls)
        other.setAttribute("aria-pressed", String(b === other));
      update(b);
    };
}
const symbols = ["NIFTY 50", "SENSEX", "BANK NIFTY", "INDIA VIX"];
function indices(items = []) {
  el("indices").replaceChildren();
  for (const [i, name] of symbols.entries()) {
    const card = node("article", "", "index");
    const roundel = node("span", "", "indexMark mark" + i);
    roundel.append(icon(["layers", "building", "wallet", "trend"][i]));
    const text = node("div");
    text.append(node("h3", name), node("span", "Unavailable · No index feed"));
    const item = items.find((entry) => entry.name === name);
    if (item) {
      const value = !item.abstained && item.data_status === "HISTORICAL" &&
        Number.isFinite(item.close) && item.close > 0
        ? item.close.toLocaleString("en-IN") + " / Historical"
        : item.data_status === "STALE" ? "Stale / withheld" : "Unavailable";
      text.replaceChildren(node("h3", name), node("span", value),
        node("small", item.source + " / " + item.source_timestamp.slice(0, 10)));
      card.title = item.source_timestamp;
    }
    card.append(roundel, text);
    el("indices").append(card);
  }
}
function sectors(items, entries, fetchBars, isCurrent) {
  const box = el("mix");
  const perf = el("sectorPerf");
  box.replaceChildren();
  perf.replaceChildren();
  const byISIN = new Map(
    items.map((i) => [i.isin, i.sector || "Unclassified"]),
  );
  if (!byISIN.size) {
    box.textContent = "No classifications to display.";
    return;
  }
  const counts = new Map();
  for (const sector of byISIN.values())
    counts.set(sector, (counts.get(sector) || 0) + 1);
  const ring = svg("svg", { viewBox: "0 0 100 100", "aria-hidden": true });
  const list = node("div", "", "breakdown");
  let offset = 0;
  const sorted = [...counts].sort((a, b) => b[1] - a[1]);
  if (sorted.length > 4)
    sorted.push(["Other", sorted.splice(3).reduce((n, v) => n + v[1], 0)]);
  for (const [i, [sector, count]] of sorted.entries()) {
    const portion = (count / byISIN.size) * 100;
    ring.append(
      svg("circle", {
        cx: 50,
        cy: 50,
        r: 40,
        fill: "none",
        class: "slice s" + i,
        pathLength: 100,
        "stroke-width": 12,
        "stroke-dasharray":
          (sorted.length > 1 ? portion - 0.55 : portion) + " 100",
        "stroke-dashoffset": -offset,
        transform: "rotate(-90 50 50)",
      }),
    );
    offset += portion;
    const row = node("div");
    row.append(
      node("i", "", "s" + i),
      node("span", sector),
      node("b", String(count)),
      node("small", Math.round(portion) + "%"),
    );
    list.append(row);
  }
  const stat = node("div", "", "ring");
  stat.append(
    ring,
    node("strong", String(byISIN.size)),
    node("small", byISIN.size === 1 ? "Company" : "Companies"),
  );
  box.append(stat, list);

  if (entries.length) {
    Promise.all(
      entries.slice(0, 12).map(async (item) => ({
        sector: item.sector || "Unclassified",
        bars: (await fetchBars(item)).bars,
      })),
    ).then((loaded) => {
      if (!isCurrent()) return;
      const bySector = new Map();
      for (const { sector, bars } of loaded) {
        const summary = windowSummary(bars);
        if (summary?.returnPct == null) continue;
        if (!bySector.has(sector)) bySector.set(sector, []);
        bySector.get(sector).push(summary.returnPct);
      }
      if (!bySector.size) return;
      const heading = node("small", "Avg window return by sector (loaded bars)");
      heading.style.display = "block";
      heading.style.marginTop = "12px";
      const listBars = node("div", "", "bar-list");
      const avgs = [...bySector.entries()].map(([sector, vals]) => [
        sector,
        vals.reduce((a, b) => a + b, 0) / vals.length,
      ]);
      const maxAbs = Math.max(...avgs.map(([, v]) => Math.abs(v)), 0.01);
      for (const [sector, avg] of avgs.sort((a, b) => b[1] - a[1])) {
        const row = node("div", "", "bar-row");
        row.append(node("span", sector));
        const track = node("div", "", "bar-track");
        const fill = node("div", "", "bar-fill");
        fill.style.width = Math.max(4, Math.round((Math.abs(avg) / maxAbs) * 100)) + "%";
        fill.style.background = avg >= 0 ? "var(--up)" : "var(--down)";
        track.append(fill);
        const val = node("b", percent(avg), color(avg));
        row.append(track, val);
        listBars.append(row);
      }
      perf.append(heading, listBars);
    });
  }
}
function comparison(entries, fetchBars) {
  const host = el("compare");
  host.replaceChildren();
  if (entries.length < 2) {
    host.append(
      node(
        "p",
        "Two listings are needed. Try All exchanges or broaden the search.",
        "state-box",
      ),
    );
    return;
  }
  const selects = entries.slice(0, 5).map((_, i) => {
    const s = document.createElement("select");
    s.setAttribute("aria-label", i > 1 ? "Optional listing " + (i + 1) : i ? "Second listing" : "First listing");
    entries.forEach((item, n) =>
      s.add(new Option(item.exchange + " · " + item.symbol, String(n))),
    );
    if (i > 1) s.add(new Option("Add listing " + (i + 1), ""));
    s.selectedIndex = i > 1 ? entries.length : i;
    host.append(s);
    return s;
  });
  const result = node("div");
  const chartBox = node("div", "", "compare-chart");
  result.style.overflowX = "auto";
  host.append(result, chartBox);
  let id = 0;
  async function refresh() {
    const current = ++id;
    chartBox.replaceChildren();
    const selected = selects.filter(s => s.value !== "");
    if (new Set(selected.map(s => s.value)).size !== selected.length) {
      result.replaceChildren(
        node("p", "Choose different listings.", "state-box"),
      );
      return;
    }
    result.replaceChildren(node("p", "Loading comparison…", "caption"));
    const pair = selected.map((s) => entries[s.selectedIndex]);
    const prices = await Promise.all(pair.map((i) => fetchBars(i)));
    if (current !== id) return;
    result.replaceChildren();
    const summaries = prices.map((x) => windowSummary(x.bars));
    /** @type {Array<[string,string[]]>} */
    const rows = [
      ["Company", pair.map((x) => x.name)],
      ["Sector", pair.map((x) => x.sector || "Unclassified")],
      ["Close", prices.map((x) => rupees(x.bars.at(-1)?.close))],
      ["1D change", prices.map((x) => percent(change(x.bars)))],
      ["Window return", summaries.map((s) => percent(s?.returnPct ?? null))],
      ["Sessions", summaries.map((s) => (s ? String(s.sessions) : "—"))],
      ["As of", prices.map((x) => x.stamp?.slice(0, 10) || "—")],
      ["Source", prices.map((x) => x.source || "—")],
      ["Status", prices.map((x) => x.status)],
    ];
    for (const [key, values] of rows) {
      const row = node("div");
      row.style.gridTemplateColumns = "110px repeat(" + pair.length + ", minmax(98px, 1fr))";
      row.append(node("span", key), ...values.map((v) => node("b", v)));
      result.append(row);
    }
    plotComparison(
      chartBox,
      { label: pair[0].symbol, bars: prices[0].bars },
      { label: pair[1].symbol, bars: prices[1].bars },
    );
  }
  for (const s of selects) s.onchange = refresh;
  refresh();
}
const lenses = [
  [
    "Intraday",
    "clock",
    null,
    "Daily bars cannot establish intraday movements. 1m/5m/15m evaluation requires an authorized minute feed.",
  ],
  [
    "Swing",
    "trend",
    "5D",
    "Review the five-session outlook and recent price range.",
  ],
  [
    "Short-Term",
    "candle",
    "20D",
    "Review the 20-session outlook with trend and volume.",
  ],
  [
    "Medium-Term",
    "layers",
    "60D",
    "Review up to 60 daily observations and the 60D historical model horizon when available.",
  ],
  [
    "Long-Term",
    "building",
    null,
    "Review reported earnings, filings and issuer events. No long-term forecast is available.",
  ],
];
function renderWindowStats(bars) {
  const host = el("windowStats");
  const s = windowSummary(bars);
  if (!s) {
    host.hidden = true;
    host.replaceChildren();
    return;
  }
  host.hidden = false;
  host.replaceChildren();
  const items = [
    ["Window return", percent(s.returnPct), color(s.returnPct)],
    ["Window high", rupees(s.high), ""],
    ["Window low", rupees(s.low), ""],
    [
      "Avg volume",
      Number.isFinite(s.avgVolume)
        ? Math.round(s.avgVolume).toLocaleString("en-IN")
        : "—",
      "",
    ],
    ["Sessions", String(s.sessions), ""],
  ];
  for (const [k, v, cls] of items) {
    const cell = node("div");
    const val = node("b", v, cls);
    cell.append(node("span", k), val);
    host.append(cell);
  }
}
function renderTrendBadge(trend) {
  const badge = el("trendBadge");
  const info = trendBadge(trend);
  if (!info) {
    badge.hidden = true;
    badge.textContent = "";
    delete badge.dataset.trend;
    return;
  }
  badge.hidden = false;
  badge.textContent = info.text;
  badge.dataset.trend = info.key;
}
export function Dashboard(api, choose, onHorizonChange = (_horizon) => {}) {
  navigation();
  indices();
  const chart = plotChart(el("plot"), el("ohlc"));
  const forecast = /** @type {HTMLSelectElement} */ (el("horizon"));
  let active = 0,
    generation = 0,
    cache = new Map(),
    lens = 1,
    report,
    selected;
  function outlook() {
    const f = report?.forecasts?.[forecast.value];
    el("signal").textContent =
      !f || f.abstained || report.abstained
        ? forecast.value +
          " · Insufficient evidence" +
          (f?.reason ? " · " + f.reason.replaceAll("_", " ") : "")
        : f.direction + " · " + pct(f.confidence) + " confidence";
    const [name, , h, description] = lenses[lens];
    const target = h ? report?.forecasts?.[String(h)] : null;
    el("lensText").textContent =
      name +
      " Research · " +
      description +
      " " +
      (target && !target.abstained && !report.abstained
        ? target.direction +
          " · " +
          pct(target.confidence) +
          " confidence · " +
          report.data_status +
          " · " +
          report.source_timestamp
        : "Insufficient forecast evidence.");
    renderTrendBadge(report?.abstained ? null : report?.trend);
  }
  for (const [i, [title, key]] of lenses.entries()) {
    const b = document.createElement("button");
    b.dataset.index = String(i);
    b.setAttribute("aria-pressed", String(i === lens));
    b.append(icon(key), node("span", title + " Research"));
    el("lensButtons").append(b);
  }
  optionGroup("lensButtons", (b) => {
    lens = Number(b.dataset.index);
    const h = lenses[lens][2];
    if (h) {
      forecast.value = h;
      onHorizonChange(h);
    }
    outlook();
  });
  forecast.onchange = () => {
    outlook();
    onHorizonChange(forecast.value);
  };
  optionGroup("period", (b) => chart.period(Number(b.dataset.length)));
  optionGroup("chartStyle", (b) => chart.line(b.dataset.icon === "trend"));
  for (const btn of el("overlays").querySelectorAll("button")) {
    btn.onclick = () => {
      const on = chart.toggleOverlay(btn.dataset.overlay);
      btn.setAttribute("aria-pressed", String(on));
    };
  }
  function reset() {
    el("allocation").replaceChildren();
    indices();
    active++;
    generation++;
    cache = new Map();
    report = selected = null;
    chart.show([]);
    renderWindowStats([]);
    renderTrendBadge(null);
    outlook();
    el("inspect").hidden = true;
    for (const id of [
      "heat",
      "mix",
      "sectorPerf",
      "compare",
      "ticker",
      "change",
      "chartStamp",
    ])
      el(id).replaceChildren();
    el("price").textContent = "—";
    el("instrument").textContent = "Select a listing";
    setBadge(el("priceSource"), "UNAVAILABLE", "Unavailable");
    setBadge(el("feed"), "UNAVAILABLE", "Loading");
    el("subtitle").textContent = "Indian equities · Research dashboard";
    el("heatNote").textContent = "Close-to-close change";
  }
  function fetchBars(item, end = undefined) {
    const key = [item.isin, item.exchange, end].join("/");
    if (!cache.has(key))
      cache.set(
        key,
        api(
          "securities/" +
            encodeURIComponent(item.isin) +
            "/candles?" +
            query({
              exchange: item.exchange,
              interval: "1D",
              limit: 60,
              source: item.sourceType,
              end,
            }),
        )
          .then((d) => {
            if (
              d.isin !== item.isin ||
              d.exchange !== item.exchange ||
              !d.source ||
              !Number.isFinite(Date.parse(d.source_timestamp))
            )
              throw Error("Unverified");
            const bars = verifiedBars(d);
            if (!bars.length) throw Error("No daily bars");
            return {
              bars,
              source: d.source,
              status: d.data_status,
              stamp: d.source_timestamp,
            };
          })
          .catch(() => ({ bars: [], status: "UNAVAILABLE" })),
      );
    return cache.get(key);
  }
  async function show(item, date = undefined, preview = false) {
    const id = ++active;
    selected = item;
    report = null;
    outlook();
    chart.show([]);
    renderWindowStats([]);
    el("inspect").hidden = false;
    el("inspect").onclick = () => {
      if (preview) choose(item);
      el("company").scrollIntoView();
    };
    el("instrument").textContent = item.name;
    el("ticker").textContent = [item.exchange, item.symbol, item.isin]
      .filter(Boolean)
      .join(" · ");
    el("price").textContent = "—";
    el("change").textContent = "";
    setBadge(el("priceSource"), "UNAVAILABLE", "Loading");
    el("chartStamp").textContent = "";
    const d = await fetchBars(item, date);
    if (id !== active) return;
    chart.show(d.bars);
    renderWindowStats(d.bars);
    setBadge(el("priceSource"), d.status);
    el("price").textContent = rupees(d.bars.at(-1)?.close);
    el("change").className = color(change(d.bars));
    el("change").textContent =
      d.bars.length > 1 ? percent(change(d.bars)) + " · 1 session" : "";
    el("chartStamp").textContent = d.source
      ? d.source +
        " · " +
        d.stamp +
        " · " +
        d.bars.length +
        " daily bars available"
      : "Price history unavailable";
  }
  function populate(data, items, venue, privateAccess) {
    const id = generation;
    if (privateAccess) {
      api("desk/indices").then((result) => {
        if (id === generation && Array.isArray(result.items)) indices(result.items);
      }).catch(() => {
        if (id === generation) indices();
      });
    }
    setBadge(el("feed"), data.data_status || "UNAVAILABLE");
    el("subtitle").textContent =
      [data.source, data.source_timestamp?.slice(0, 10)]
        .filter(Boolean)
        .join(" · ") || "Indian equities";
    const entries = items.flatMap((item) =>
      Object.entries(item.listings)
        .filter(([ex]) => !venue || venue === ex)
        .map(([exchange, symbol]) => ({
          ...item,
          exchange,
          symbol,
          sourceType: privateAccess ? "archive" : "demo",
        })),
    );
    sectors(items, entries, fetchBars, () => id === generation);
    const preview = entries.slice(0, 6);
    el("heatNote").textContent =
      "Daily change · " +
      preview.length +
      (preview.length === 1 ? " listing" : " listings") +
      " on this page";
    if (!preview.length)
      el("heat").append(node("p", "No verified listings.", "caption"));
    for (const item of preview) {
      const tile = document.createElement("button");
      tile.append(node("b", item.symbol), node("small", item.exchange));
      tile.onclick = () => choose(item);
      el("heat").append(tile);
      fetchBars(item).then((d) => {
        if (id !== generation) return;
        const value = change(d.bars);
        tile.className = color(value);
        tile.append(node("strong", percent(value)), node("small", d.status));
        tile.title = [d.source, d.stamp].filter(Boolean).join(" · ");
      });
    }
    portfolio(el("allocation"), entries);
    comparison(entries, fetchBars);
    if (entries.length) show(entries[0], undefined, true);
  }
  return {
    reset,
    populate,
    show,
    analysis(data) {
      if (selected && (!data.isin || data.isin === selected.isin)) {
        report = data;
        outlook();
      }
    },
    selected: () => selected,
  };
}
