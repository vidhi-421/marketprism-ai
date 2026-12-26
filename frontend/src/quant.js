import { fixedNum, label, pct, query, setBadge } from "./model.js";
import { rupees } from "./risk.js";

function node(tag, text = "", cls = "") {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  return n;
}

export function breakoutLabel(bo) {
  if (!bo) return "—";
  const text =
    bo.state === "breakout"
      ? "Breakout"
      : bo.state === "breakdown"
        ? "Breakdown"
        : "Inside range";
  return text + (bo.volume_confirmed ? " (vol confirmed)" : "");
}

// A stale, mismatched or incomplete response must never reveal forecast values.
export function verifiedForecast(card, item, horizon) {
  if (!card || card.horizon !== horizon || card.exchange !== item.exchange)
    return null;
  if (card.abstained === true) return card;
  if (
    card.abstained !== false ||
    card.isin !== item.isin ||
    !["HISTORICAL", "DEMO", "DELAYED", "RESEARCH_ONLY"].includes(card.data_status) ||
    card.evidence !== "HISTORICAL_ONLY" ||
    !card.source_timestamp || !card.model_version ||
    ![card.probability_up, card.probability_down, card.expected_return_pct,
      card.downside_risk, card.confidence].every(Number.isFinite) ||
    ![card.probability_up, card.probability_down, card.downside_risk, card.confidence]
      .every((n) => n >= 0 && n <= 1) ||
    Math.abs(card.probability_up + card.probability_down - 1) > 1e-7 ||
    !Array.isArray(card.interval90) || card.interval90.length !== 2 ||
    !card.interval90.every(Number.isFinite) || card.interval90[0] >= card.interval90[1]
  ) return null;
  return card;
}

export function QuantPanel(host, badge, api) {
  let current = null;
  let generation = 0;

  function kpi(title, value, sub = "") {
    const box = node("div", "", "kpi");
    box.append(node("span", title), node("strong", value));
    if (sub) box.append(node("small", sub));
    return box;
  }

  function renderEmpty(msg = "Select a listing to compute quantitative analytics and scenario tests.") {
    setBadge(badge, "UNAVAILABLE", "Select listing");
    host.replaceChildren(node("p", msg, "state-box"));
  }

  function appendForecast(fc, horizon) {
    if (!fc) {
      host.append(node("p", "Forecast unavailable for " + horizon + ".", "state-box"));
    } else {
      host.append(node("p", label(fc), "caption"));
      const fcBox = node("div", "", "state-box");
      fcBox.append(
        node(
          "strong",
          "Forecast card (" +
            fc.horizon +
            " · " +
            (fc.abstained ? "Abstained" : "Active") +
            "): ",
        ),
        fc.abstained
          ? "No estimate · " +
            (fc.abstention_reasons || []).join(", ") +
            (fc.expires_at ? " · Expiry " + fc.expires_at : "")
          : "Expected " +
            fixedNum(fc.expected_return_pct, 2) +
            "% (" +
            rupees(fc.expected_move_inr) +
            ") · Range " +
            (fc.estimated_price_range ? fc.estimated_price_range.map(rupees).join(" – ") : "—") +
            " · P(up) " +
            pct(fc.probability_up) +
            " / P(down) " +
            pct(fc.probability_down) +
            " · Confidence " + pct(fc.confidence) +
            " · Downside " + pct(fc.downside_risk) +
            " · Expiry " +
            (fc.expires_at || "—"),
      );
      host.append(fcBox);
      if (fc.disclaimer) host.append(node("p", fc.disclaimer, "caption"));
    }
  }

  async function load(item, horizon = "1D") {
    const id = ++generation;
    current = item;
    if (item?.date) {
      setBadge(badge, "HISTORICAL", "Historical replay");
      host.replaceChildren(node("p", "Current forecasts and simulations are hidden during historical replay.", "state-box"));
      return;
    }
    if (!item) {
      renderEmpty();
      return;
    }
    setBadge(badge, item.sourceType === "demo" ? "DEMO" : "HISTORICAL", "Loading");
    host.replaceChildren(node("p", "Computing quantitative analytics…", "caption"));
    const source = item.sourceType === "demo" ? "demo" : "archive";
    const [qa, fc] = await Promise.all([
      api(
        "securities/" +
          encodeURIComponent(item.isin) +
          "/quant-analytics?" +
          query({ exchange: item.exchange, source }),
      ).catch(() => null),
      source === "archive"
        ? api("forecast", { isin: item.isin, exchange: item.exchange, horizon })
            .then((card) => verifiedForecast(card, item, horizon))
            .catch(() => null)
        : api(
            "securities/" + encodeURIComponent(item.isin) + "/forecast-card?" +
              query({ exchange: item.exchange, horizon, source }),
          ).catch(() => null),
    ]);
    if (id !== generation) return;
    if (!qa) {
      renderEmpty("Quantitative analytics unavailable for this listing.");
      if (fc) setBadge(badge, fc.data_status || "UNAVAILABLE");
      appendForecast(fc, horizon);
      return;
    }
    setBadge(badge, qa.data_status || "UNAVAILABLE");
    host.replaceChildren();
    host.append(node("p", label(qa), "caption"));

    const stats = qa.statistics || {};
    const vol = qa.volatility || {};
    const tr = qa.trend || {};
    const mom = qa.momentum || {};
    const v = qa.volume || {};
    const st = qa.structure || {};

    const grid = node("div", "", "kpi-grid");
    grid.append(
      kpi("WMA 20", fixedNum(tr.wma20, 2)),
      kpi(
        "ADX 14",
        tr.adx14 ? fixedNum(tr.adx14.adx, 1) : "—",
        tr.adx14
          ? "+DI " + fixedNum(tr.adx14.plus_di, 1) + " / -DI " + fixedNum(tr.adx14.minus_di, 1)
          : "Need 29+ sessions",
      ),
      kpi("ROC 10", pct(mom.roc10)),
      kpi(
        "Stochastic (14,3)",
        mom.stochastic14 ? fixedNum(mom.stochastic14.k, 1) : "—",
        mom.stochastic14 ? "%D " + fixedNum(mom.stochastic14.d, 1) : "",
      ),
      kpi("OBV", v.obv != null ? Math.round(v.obv).toLocaleString("en-IN") : "—"),
      kpi("Vol SMA 20", v.volume_sma20 != null ? Math.round(v.volume_sma20).toLocaleString("en-IN") : "—"),
      kpi("Structure (20D)", breakoutLabel(st.breakout20)),
      kpi(
        "Ann. Volatility",
        pct(vol.annualized_volatility),
        "Downside " + pct(vol.downside_deviation_annual),
      ),
      kpi(
        "Sharpe / Sortino",
        fixedNum(stats.sharpe, 2) + " / " + fixedNum(stats.sortino, 2),
        "Rf " + pct(stats.assumptions?.risk_free_annual) + " · 252d",
      ),
      kpi(
        "VaR 95% / ES",
        stats.var95 ? pct(stats.var95.var) : "—",
        stats.var95 ? "ES " + pct(stats.var95.expected_shortfall) : "",
      ),
    );
    host.append(grid);

    appendForecast(fc, horizon);

    const mc = qa.monte_carlo20;
    if (mc && !mc.abstained) {
      const mcBox = node("details");
      mcBox.append(node("summary", "Seeded 20-session Monte Carlo scenarios (SCENARIO_ONLY)"));
      const mcGrid = node("div", "", "kpi-grid");
      mcGrid.append(
        kpi("P05", rupees(mc.p05_price)),
        kpi("P25", rupees(mc.p25_price)),
        kpi("Median (P50)", rupees(mc.p50_price)),
        kpi("P75", rupees(mc.p75_price)),
        kpi("P95", rupees(mc.p95_price)),
        kpi("P(Positive)", pct(mc.prob_positive), "Seed " + mc.seed + " · " + mc.paths + " paths"),
      );
      mcBox.append(mcGrid, node("p", mc.disclaimer, "caption"));
      host.append(mcBox);
    }

    // Target-arrival probability form
    const form = document.createElement("form");
    form.className = "line";
    form.style.marginTop = "14px";
    const pxLabel = node("label", "Target price (₹) ");
    const pxInput = document.createElement("input");
    Object.assign(pxInput, {
      name: "target_price",
      type: "number",
      step: "0.01",
      min: "0.01",
      required: true,
      placeholder: qa.reference_price ? String(Math.round(qa.reference_price * 1.05)) : "105",
    });
    pxLabel.append(pxInput);
    const daysLabel = node("label", "Horizon (sessions) ");
    const daysInput = document.createElement("input");
    Object.assign(daysInput, {
      name: "horizon_days",
      type: "number",
      min: "1",
      max: "252",
      value: "20",
      required: true,
    });
    daysLabel.append(daysInput);
    const submitBtn = node("button", "Estimate target arrival");
    const taOut = node("div");
    form.append(pxLabel, daysLabel, submitBtn);
    form.onsubmit = async (e) => {
      e.preventDefault();
      const reqId = ++generation;
      taOut.replaceChildren(node("p", "Running seeded first-passage simulation…", "caption"));
      try {
        const d = await api(
          "securities/" + encodeURIComponent(item.isin) + "/target-arrival",
          {
            exchange: item.exchange,
            source,
            target_price: Number(pxInput.value),
            horizon_days: Number(daysInput.value),
          },
        );
        if (reqId !== generation) return;
        taOut.replaceChildren();
        if (d.abstained) {
          taOut.append(
            node("p", "INSUFFICIENT_EVIDENCE · " + (d.reason || "Not enough history"), "state-box stale"),
          );
          return;
        }
        const tGrid = node("div", "", "kpi-grid");
        tGrid.append(
          kpi("Empirical hit rate", pct(d.empirical_hit_probability), d.empirical_windows + " windows"),
          kpi("MC hit probability", pct(d.mc_hit_probability), d.mc_paths + " paths · Seed " + d.seed),
          kpi("MC miss probability", pct(d.mc_miss_probability)),
          kpi(
            "Median sessions to hit",
            d.mc_time_to_hit ? fixedNum(d.mc_time_to_hit.median_days, 1) + "d" : "—",
            d.mc_time_to_hit
              ? "P25 " + fixedNum(d.mc_time_to_hit.p25_days, 0) + "d · P75 " + fixedNum(d.mc_time_to_hit.p75_days, 0) + "d"
              : "No path touched target",
          ),
        );
        taOut.append(tGrid, node("p", d.disclaimer, "caption"));
      } catch {
        if (reqId === generation)
          taOut.replaceChildren(node("p", "Target-arrival simulation unavailable.", "state-box error"));
      }
    };
    host.append(form, taOut);
  }

  renderEmpty();
  return {
    load,
    reset() {
      generation++;
      current = null;
      renderEmpty();
    },
    current: () => current,
  };
}
