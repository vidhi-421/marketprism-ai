import { test } from "node:test";
import { change, percent, verifiedBars } from "./src/chart.js";
test("optional notes display only the selected language and retain the disclaimer", () => {
  const data = {
    explanation: {
      provider: "Local",
      english: "English text",
      hinglish: "Data ki jaankari",
      disclaimer: "Educational guidance only.",
    },
  };
  assert.equal(noteText({}), "");
  assert.equal(
    noteText(data, "hinglish"),
    " · Local · Data ki jaankari Educational guidance only.",
  );
  assert.match(noteText(data, "english"), /English text/);
});
test("larger hypothetical shocks remain separate from existing scenarios", () => {
  const rows = impactRows({
    declines: [{ decline: 0.1, loss_inr: 10, portfolio_loss: 0.01 }],
    stress: [{ decline: 0.5, loss_inr: 50, portfolio_loss: 0.05 }],
  });
  assert.deepEqual(rows[1], ["50.0%", "₹50.00", "5.0%"]);
});
test("chart accepts only ordered, valid bars with an available status", () => {
  const bar = {
    timestamp: "2025-01-01",
    open: 100,
    high: 101,
    low: 98,
    close: 100,
    volume: 100,
  };
  const data = { data_status: "HISTORICAL", candles: [bar] };
  for (const data_status of ["DEMO", "DELAYED", "LIVE", "HISTORICAL"])
    assert.deepEqual(verifiedBars({ ...data, data_status }), [bar]);
  for (const patch of [
    { abstained: true },
    { data_status: "STALE" },
    { candles: [bar, bar] },
    { candles: [{ ...bar, low: 101 }] },
  ])
    assert.deepEqual(verifiedBars({ ...data, ...patch }), []);
});
test("daily changes distinguish missing history from flat sessions", () => {
  const bars = [{ close: 100 }, { close: 103 }];
  assert.equal(percent(change(bars)), "+3.00%");
  assert.equal(percent(change(bars.slice(1))), "—");
  assert.equal(percent(0), "0.00%");
});
import { suitability } from "./src/planning.js";
import assert from "node:assert/strict";
import {
  noteText,
  explain,
  label,
  pct,
  forecastRows,
  query,
} from "./src/model.js";
import { rangeText, impactRows, rupees } from "./src/risk.js";
test("readiness and evidence override profile matching", () => {
  const item = {
    suitability: { balanced: "May be suitable for further research." },
  };
  assert.equal(
    suitability({ ready: false }, item, "balanced"),
    "Do not allocate currently.",
  );
  assert.equal(
    suitability({ ready: true }, { ...item, abstained: true }, "balanced"),
    "Insufficient evidence",
  );
  assert.equal(
    suitability({ ready: true }, item, "balanced"),
    item.suitability.balanced,
  );
});
test("allocation uses Indian rupees and never substitutes a missing value", () => {
  assert.equal(rupees(100000), "₹1,00,000.00");
  assert.equal(rangeText(null), "Unavailable");
  assert.equal(
    rangeText({ allocation_max: 0.025, allocation_max_inr: 2500 }),
    "0% – 2.5% · up to ₹2,500.00",
  );
});
test("hypothetical impact rows separate security declines and capital losses", () => {
  const data = {
    at_stop: null,
    declines: [0.01, 0.03, 0.05, 0.1].map((decline) => ({
      decline,
      loss_inr: 10000 * decline,
      portfolio_loss: decline / 10,
    })),
  };
  assert.deepEqual(impactRows(data), [
    ["1.0%", "₹100.00", "0.1%"],
    ["3.0%", "₹300.00", "0.3%"],
    ["5.0%", "₹500.00", "0.5%"],
    ["10.0%", "₹1,000.00", "1.0%"],
  ]);
  data.at_stop = { decline: 0.04, loss_inr: 400, portfolio_loss: 0.004 };
  assert.deepEqual(impactRows(data)[0], [
    "Reference · 4.0%",
    "₹400.00",
    "0.4%",
  ]);
});
test("filters encode exchange names and symbols, retaining zero offsets", () => {
  assert.equal(
    String(
      query({
        exchange: "NSE",
        q: "A&B",
        offset: 0,
        sector: "",
        industry: null,
      }),
    ),
    "exchange=NSE&q=A%26B&offset=0",
  );
});
test("status and provenance remain explicit", () => {
  assert.equal(
    label({ data_status: "DEMO", abstained: true }),
    "DEMO · Abstained",
  );
  assert.match(
    label({
      data_status: "NSE_DELAYED",
      source_timestamp: "2026-03-31",
      exchange: "NSE",
    }),
    /NSE_DELAYED · NSE · As of 2026-03-31/,
  );
  assert.equal(label({}), "UNAVAILABLE");
});
test("abstention hides direction and missing scores stay missing", () => {
  assert.equal(pct(0), "0.0%");
  assert.deepEqual(
    forecastRows({
      forecasts: {
        "5D": {
          direction: "up",
          abstained: true,
          reason: "low_confidence",
          walk_forward: { correct: 0, evaluated: 0 },
        },
      },
    }),
    [["5D", "low_confidence", "—", "—", "0 / 0", "—"]],
  );
});
test("pattern descriptions carry shape confidence", () => {
  assert.match(
    explain({ name: "Hammer", direction: "bullish", confidence: 0.8 }),
    /80.0% shape confidence. Long lower wick/,
  );
});
import {
  sma,
  ema,
  bollinger,
  rollingVwap,
  windowSummary,
  normalizedSeries,
} from "./src/chart.js";
import { trendBadge, statusKind, explainReason, fixedNum, displayStatusLabel } from "./src/model.js";
import { mlMetricsRows } from "./src/ml.js";

test("technical overlay helpers compute accurate values on verified bars", () => {
  const bars = Array.from({ length: 5 }, (_, i) => ({
    timestamp: `2025-01-0${i + 1}`,
    open: 100 + i,
    high: 102 + i,
    low: 98 + i,
    close: 100 + i,
    volume: 100,
  }));
  assert.deepEqual(sma(bars, 3), [null, null, 101, 102, 103]);
  const e = ema(bars, 3);
  assert.equal(e[0], null);
  assert.equal(e[1], null);
  assert.equal(e[2], 101);
  assert.equal(e[3], 102);
  const bb = bollinger(bars, 3, 2);
  assert.equal(bb.upper[1], null);
  assert.ok(bb.upper[4] > 103 && bb.lower[4] < 103);
  const v = rollingVwap(bars, 2);
  assert.equal(v[0], 100);
  assert.equal(v[1], 100.5);
});

test("windowSummary and normalizedSeries handle edge cases honestly", () => {
  assert.equal(windowSummary([]), null);
  assert.deepEqual(normalizedSeries([]), []);
  const bars = [
    { timestamp: "2025-01-01", open: 100, high: 105, low: 95, close: 100, volume: 1000 },
    { timestamp: "2025-01-02", open: 100, high: 112, low: 99, close: 110, volume: 2000 },
  ];
  const s = windowSummary(bars);
  assert.equal(s.sessions, 2);
  assert.ok(Math.abs(s.returnPct - 10) < 1e-9);
  assert.equal(s.high, 112);
  assert.equal(s.low, 95);
  assert.equal(s.avgVolume, 1500);
  const n = normalizedSeries(bars);
  assert.equal(n[0].value, 0);
  assert.ok(Math.abs(n[1].value - 10) < 1e-9);
});

test("trend badges, status normalization, and bilingual abstention reasons", () => {
  assert.deepEqual(trendBadge("up"), { key: "bullish", text: "Bullish" });
  assert.deepEqual(trendBadge("down"), { key: "bearish", text: "Bearish" });
  assert.deepEqual(trendBadge("sideways"), { key: "sideways", text: "Sideways" });
  assert.equal(trendBadge("unknown"), null);
  assert.equal(statusKind("HISTORICAL", true), "STALE");
  assert.equal(statusKind("weird"), "UNAVAILABLE");
  assert.equal(displayStatusLabel("HISTORICAL"), "REAL HISTORICAL DATA");
  assert.equal(displayStatusLabel("DEMO"), "DEMO DATA");
  assert.equal(displayStatusLabel("HISTORICAL", { stale: true }), "STALE DATA");
  assert.equal(displayStatusLabel("HISTORICAL", { experimental: true }), "EXPERIMENTAL MODEL");
  assert.equal(displayStatusLabel("HISTORICAL", { insufficient: true }), "INSUFFICIENT EVIDENCE");
  assert.match(explainReason("feature_drift", "english"), /drift limit/i);
  assert.match(explainReason("feature_drift", "hinglish"), /training data/i);
  assert.equal(fixedNum(0.123456, 3), "0.123");
  assert.equal(fixedNum(null, 3), "—");
});

test("mlMetricsRows renders full classification and regression evaluation fields", () => {
  const rows = mlMetricsRows({
    xgboost: {
      n: 42,
      accuracy: 0.619,
      precision: 0.65,
      recall: 0.58,
      f1: 0.613,
      mae: 0.0123,
      rmse: 0.0189,
      brier: 0.221,
      coverage: 0.88,
    },
  });
  assert.deepEqual(rows, [
    [
      "xgboost",
      "42",
      "61.9%",
      "65.0%",
      "58.0%",
      "61.3%",
      "0.0123",
      "0.0189",
      "0.2210",
      "88.0%",
    ],
  ]);
});
import { breakoutLabel } from "./src/quant.js";
test("breakoutLabel formats structure states honestly", () => {
  assert.equal(breakoutLabel(null), "—");
  assert.equal(
    breakoutLabel({ state: "breakout", volume_confirmed: true }),
    "Breakout (vol confirmed)",
  );
  assert.equal(
    breakoutLabel({ state: "breakdown", volume_confirmed: false }),
    "Breakdown",
  );
  assert.equal(
    breakoutLabel({ state: "inside_range", volume_confirmed: false }),
    "Inside range",
  );
});

import { MLDashboard, researchSummary } from "./src/ml.js";
import { QuantPanel, verifiedForecast } from "./src/quant.js";

test("research and waiting states never manufacture forecasts", () => {
  for (const state of ["RESEARCH_ONLY", "REAL_DATA_PENDING", "INSUFFICIENT_EVIDENCE"])
    assert.equal(statusKind(state), state);
  assert.match(researchSummary({
    data_status: "REAL_DATA_PENDING", training: "REAL_TRAINING_BLOCKED",
  }, "1D"), /REAL_TRAINING_BLOCKED/);
  for (const h of ["1D", "5D", "20D", "60D"]) {
    const report = {
      data_status: "RESEARCH_ONLY", model_version: "daily-v2", source_timestamp: "2024-02-01",
      horizons: { [h]: { abstained: true, reasons: ["missing_fit_history"] } },
    };
    const text = researchSummary(report, h);
    for (const value of [h, report.model_version, report.source_timestamp, "INSUFFICIENT_EVIDENCE", "missing_fit_history"])
      assert.ok(text.includes(value));
    assert.ok(!text.includes("LIVE"));
  }
});

test("replay isolates current forecasts and historical outcomes stay on their own horizon", async () => {
  const calls = [];
  const api = async (path) => { calls.push(path); return { data_status: "DEMO" }; };
  const element = () => ({
    dataset: {}, children: [], setAttribute() {},
    append(...nodes) { this.children.push(...nodes); },
    replaceChildren(...nodes) { this.children = nodes; },
  });
  const old = globalThis.document;
  globalThis.document = { createElement: element };
  try {
    const host = element();
    const ml = MLDashboard(host, element(), element(), api);
    const quant = QuantPanel(element(), element(), api);
    const item = { sourceType: "archive", date: "2023-01-01" };
    await ml.loadForListing(item, true);
    await quant.load(item, "60D");
    ml.setHorizon("60D");
    assert.deepEqual(calls, []);
    await ml.loadForListing({sourceType:"archive"}, true);
    ml.setModels({ data_status: "HISTORICAL", abstained: true,
      ledger: { "60D": { n: 4, last_target: "2024-03-12" } } });
    assert.match(JSON.stringify(host), /2024-03-12/);
    ml.setHorizon("5D");
    assert.doesNotMatch(JSON.stringify(host), /2024-03-12/);
    await ml.loadForListing({sourceType:"demo"}, false);
    assert.deepEqual(calls, ["accuracy?horizon=1D"]);
  } finally {
    if (old) globalThis.document = old;
    else delete globalThis.document;
  }
});

test("private forecast values require the selected listing, horizon and valid evidence", () => {
  const item = { exchange: "NSE", isin: "fixture" };
  const card = { ...item, horizon: "1D", model_version: "fixture", data_status: "RESEARCH_ONLY",
    source_timestamp: "2025-01-01", evidence: "HISTORICAL_ONLY", abstained: false,
    probability_up: 0.7, probability_down: 0.3, confidence: 0.7, expected_return_pct: 2,
    interval90: [-0.01, 0.05], downside_risk: 0.01 };
  assert.equal(verifiedForecast(card, item, "1D"), card);
  for (const change of [{ isin: "other" }, { exchange: "BSE" }, { horizon: "5D" },
    { data_status: "STALE" }, { data_status: "LIVE" }, { probability_up: 1.1 },
    { evidence: "INSUFFICIENT_EVIDENCE" }, { interval90: [1, -1] }, { confidence: null }])
    assert.equal(verifiedForecast({ ...card, ...change }, item, "1D"), null);
});

import { questionBody, answerLines } from "./src/chat.js";
test("follow-ups send only selectors and force archive mode for replay", () => {
  for (const h of ["1D", "5D", "20D", "60D"]) {
    const body = questionBody(" explain ", "hinglish", "test", "BSE", h, "risk", "2025-01-02", "market");
    assert.deepEqual(body.context, { exchange: "BSE", symbol: "TEST", horizon: h, previous: "risk", as_of: "2025-01-02" });
    assert.equal(body.question, "explain");
  }
  assert.equal(questionBody("overview", "english", "", "NSE", "1D", "", "", "market").context, undefined);
});
test("chat abstention withholds scores and preserves source, reason and disclaimer", () => {
  assert.match(answerLines({}, "english")[0], /No verified/);
  const card = { data_status: "STALE", source: "Archive", answer: "Insufficient data", confidence: 0.9,
    abstained: true, reason: "forecast_expired", disclaimer: "Educational only" };
  const text = answerLines(card, "english").join(" ");
  for (const word of ["STALE", "Archive", "forecast_expired", "Educational only"]) assert.ok(text.includes(word));
  assert.ok(!text.includes("90%"));
  assert.ok(answerLines({ ...card, abstained: false, data_status: "RESEARCH_ONLY" }, "english").join(" ").includes("90.0%"));
});

import { allocation, alerts } from "./src/analyzer.js";

test("allocation combines both venues by ISIN and preserves unknown sectors", () => {
  const rows = [{isin:"A", sector:"IT", amount:60}, {isin:"A", sector:"IT", amount:15}, {isin:"B", amount:25}];
  const result = allocation(rows);
  assert.equal(result.companies.get("A"), 0.75);
  assert.equal(result.hhi, 0.625);
  assert.equal(result.sectors.get("Unclassified"), 0.25);
  assert.equal(allocation([]), null);
  assert.equal(allocation([...rows,{amount:-1}]), null);
});

test("only matched historical evidence triggers session alerts", () => {
  const pulse = { data_status:"HISTORICAL", selected:{volume_ratio:2}, notices:[{kind:"news"}] };
  assert.equal(alerts(pulse, 2).length, 2);
  assert.equal(alerts(pulse, 3).length, 1);
  for (const data_status of ["DEMO","STALE","UNAVAILABLE"]) assert.deepEqual(alerts({...pulse,data_status}, 1), []);
});

test("static hosting uses the built desk and private same-origin API", async () => {
  const { readFile } = await import("node:fs/promises");
  for (const prefix of ["", "../"]) {
    const config = JSON.parse(await readFile(new URL(prefix + "vercel.json", import.meta.url), "utf8"));
    assert.equal(config.outputDirectory, prefix ? "frontend/dist" : "dist");
    assert.equal(config.rewrites[0].source, "/v1/:path*");
    assert.equal(config.rewrites[0].destination, "https://marketprism-ai.onrender.com/v1/:path*");
    assert.match(config.headers[0].headers[0].value, /no-store/);
    for (const path of ["/health", "/ready"]) {
      assert.equal(config.rewrites.find(r => r.source === path)?.destination,
        "https://marketprism-ai.onrender.com" + path);
      assert.match(config.headers.find(r => r.source === path)?.headers[0].value, /no-store/);
    }
  }
});

test("private cohort metrics stay separate from release status", () => {
  const result = researchSummary({data_status:"RESEARCH_ONLY", promoted:false, horizons:{
    "5D":{abstained:true,holdout:{validation_selected:{balanced_accuracy:0.5,ece:0.04,width:0.08,screen_abstention:1}}}
  }}, "5D");
  assert.match(result, /Balanced accuracy 50/);
  assert.match(result, /No released forecast/);
  assert.match(result, /INSUFFICIENT_EVIDENCE/);
});
