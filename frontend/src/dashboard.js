import {
  change,
  color,
  percent,
  plotChart,
  svg,
  verifiedBars,
} from "./chart.js";
import { pct, query } from "./model.js";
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
function indices() {
  for (const [i, name] of symbols.entries()) {
    const card = node("article", "", "index");
    const roundel = node("span", "", "indexMark mark" + i);
    roundel.append(icon(["layers", "building", "wallet", "trend"][i]));
    const text = node("div");
    text.append(node("h3", name), node("span", "Unavailable"));
    card.append(roundel, text);
    el("indices").append(card);
  }
}
function sectors(items) {
  const box = el("mix");
  box.replaceChildren();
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
}
function comparison(entries, fetchBars) {
  const host = el("compare");
  host.replaceChildren();
  if (entries.length < 2) {
    host.textContent =
      "Two listings are needed. Try All exchanges or broaden the search.";
    return;
  }
  const selects = [0, 1].map((i) => {
    const s = document.createElement("select");
    s.setAttribute("aria-label", i ? "Second listing" : "First listing");
    entries.forEach((item, n) =>
      s.add(new Option(item.exchange + " · " + item.symbol, String(n))),
    );
    s.selectedIndex = i;
    host.append(s);
    return s;
  });
  const result = node("div");
  host.append(result);
  let id = 0;
  async function refresh() {
    const current = ++id;
    if (selects[0].value === selects[1].value) {
      result.textContent = "Choose different listings.";
      return;
    }
    result.textContent = "Loading comparison…";
    const pair = selects.map((s) => entries[s.selectedIndex]);
    const prices = await Promise.all(pair.map((i) => fetchBars(i)));
    if (current !== id) return;
    result.replaceChildren();
    /** @type {Array<[string,string[]]>} */
    const rows = [
      ["Company", pair.map((x) => x.name)],
      ["Sector", pair.map((x) => x.sector || "Unclassified")],
      ["Close", prices.map((x) => rupees(x.bars.at(-1)?.close))],
      ["Change", prices.map((x) => percent(change(x.bars)))],
      ["As of", prices.map((x) => x.stamp?.slice(0, 10) || "—")],
      ["Source", prices.map((x) => x.source || "—")],
      ["Status", prices.map((x) => x.status)],
    ];
    for (const [key, values] of rows) {
      const row = node("div");
      row.append(node("span", key), ...values.map((v) => node("b", v)));
      result.append(row);
    }
  }
  for (const s of selects) s.onchange = refresh;
  refresh();
}
const lenses = [
  [
    "Intraday",
    "clock",
    null,
    "Daily bars cannot establish intraday movements.",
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
    null,
    "Review up to 60 daily observations. No medium-term forecast is available.",
  ],
  [
    "Long-Term",
    "building",
    null,
    "Review reported earnings, filings and issuer events. No long-term forecast is available.",
  ],
];
export function Dashboard(api, choose) {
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
    if (h) forecast.value = h;
    outlook();
  });
  forecast.onchange = outlook;
  optionGroup("period", (b) => chart.period(Number(b.dataset.length)));
  optionGroup("chartStyle", (b) => chart.line(b.dataset.icon === "trend"));
  function reset() {
    active++;
    generation++;
    cache = new Map();
    report = selected = null;
    chart.show([]);
    outlook();
    el("inspect").hidden = true;
    for (const id of [
      "heat",
      "mix",
      "compare",
      "ticker",
      "change",
      "chartStamp",
    ])
      el(id).replaceChildren();
    el("price").textContent = "—";
    el("instrument").textContent = "Select a listing";
    el("priceSource").textContent = "Unavailable";
    el("feed").textContent = "Loading";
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
    el("priceSource").textContent = "Loading";
    el("chartStamp").textContent = "";
    const d = await fetchBars(item, date);
    if (id !== active) return;
    chart.show(d.bars);
    el("priceSource").textContent = d.status;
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
    el("feed").textContent = data.data_status || "UNAVAILABLE";
    el("subtitle").textContent =
      [data.source, data.source_timestamp?.slice(0, 10)]
        .filter(Boolean)
        .join(" · ") || "Indian equities";
    sectors(items);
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
    const preview = entries.slice(0, 6);
    el("heatNote").textContent =
      "Daily change · " +
      preview.length +
      (preview.length === 1 ? " listing" : " listings") +
      " on this page";
    if (!preview.length) el("heat").textContent = "No verified listings.";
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
  };
}
