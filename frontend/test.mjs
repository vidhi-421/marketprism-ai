import { test } from "node:test";
import assert from "node:assert/strict";
import { explain, label, pct, forecastRows, query } from "./src/model.js";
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
