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
