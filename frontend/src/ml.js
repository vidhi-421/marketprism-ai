import { explainReason, fixedNum, label, pct, setBadge, trendBadge } from "./model.js";

function node(tag, text = "", cls = "") {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  return n;
}

function table(headers, rows) {
  const wrap = node("div", "", "table-scroll");
  const t = document.createElement("table");
  const head = t.createTHead().insertRow();
  for (const h of headers) head.append(node("th", h));
  const body = t.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    for (const val of row) tr.append(node("td", val ?? "—"));
  }
  wrap.append(t);
  return wrap;
}

export function mlMetricsRows(split) {
  if (!split || typeof split !== "object") return [];
  return Object.entries(split).map(([name, s]) => [
    name,
    String(s.n ?? "—"),
    pct(s.accuracy),
    pct(s.precision),
    pct(s.recall),
    pct(s.f1),
    fixedNum(s.mae, 4),
    fixedNum(s.rmse, 4),
    fixedNum(s.brier, 4),
    pct(s.coverage),
  ]);
}

export function MLDashboard(host, badge, langToggle, api) {
  let locale = "english";
  let currentHorizon = "1D";
  let modelData = null;
  let analysisData = null;
  let ledgerData = null;
  let context = null;
  let generation = 0;

  langToggle.onclick = () => {
    locale = locale === "english" ? "hinglish" : "english";
    langToggle.textContent = locale === "english" ? "Hinglish" : "English";
    langToggle.setAttribute("aria-pressed", String(locale === "hinglish"));
    render();
  };

  function kpi(title, value, sub = "") {
    const box = node("div", "", "kpi");
    box.append(node("span", title), node("strong", value));
    if (sub) box.append(node("small", sub));
    return box;
  }

  function renderMetricsBlock(title, split) {
    const rows = mlMetricsRows(split);
    if (!rows.length) return null;
    const wrap = node("div");
    wrap.append(node("h3", title));
    wrap.append(
      table(
        [
          "Model",
          "n",
          "Accuracy",
          "Precision",
          "Recall",
          "F1",
          "MAE",
          "RMSE",
          "Brier",
          "Coverage",
        ],
        rows,
      ),
    );
    return wrap;
  }

  function renderImportance(importance) {
    if (!importance || typeof importance !== "object") return null;
    const entries = Object.entries(importance)
      .filter(([, v]) => Number.isFinite(v) && v >= 0)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 8);
    if (!entries.length) return null;
    const max = entries[0][1] || 1;
    const wrap = node("div");
    wrap.append(node("h3", "Top model feature weights"));
    const list = node("div", "", "bar-list");
    for (const [name, val] of entries) {
      const row = node("div", "", "bar-row");
      row.append(node("span", name));
      const track = node("div", "", "bar-track");
      const fill = node("div", "", "bar-fill");
      fill.style.width = Math.max(2, Math.round((val / max) * 100)) + "%";
      track.append(fill);
      row.append(track, node("b", val.toFixed(3)));
      list.append(row);
    }
    wrap.append(list);
    return wrap;
  }

  function renderIntradayNote() {
    const box = node("div", "", "state-box");
    const msg =
      locale === "hinglish"
        ? "Intraday controls (1m, 5m, 15m) abhi inactive hain. Backend intraday module sirf evaluation ke liye hai; authorized minute feed aur exchange calendar ke bina predictions nahi dikhaye jaate."
        : "Intraday controls (1m, 5m, 15m) are prepared but inactive. Intraday processing is evaluation-only and requires an authorized minute feed, explicit IST session calendar, and an enabled backend endpoint.";
    box.append(node("strong", "Intraday (1m / 5m / 15m) · Unavailable · "), msg);
    return box;
  }

  function renderHorizonSelector() {
    const wrap = node("div", "", "line");
    const tabs = node("div", "", "tabs");
    tabs.setAttribute("role", "group");
    tabs.setAttribute("aria-label", "ML forecast horizon");
    for (const h of ["1D", "5D", "20D", "60D"]) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = h;
      b.setAttribute("aria-pressed", String(h === currentHorizon));
      b.onclick = () => {
        currentHorizon = h;
        const syncSelect = /** @type {HTMLSelectElement | null} */ (
          document.getElementById("horizon")
        );
        if (syncSelect && syncSelect.value !== h) {
          syncSelect.value = h;
          syncSelect.dispatchEvent(new Event("change"));
        }
        loadLedger(h);
        render();
      };
      tabs.append(b);
    }
    wrap.append(tabs);
    return wrap;
  }

  function renderLedgerSummary() {
    if (!ledgerData) return null;
    const box = node("div");
    box.append(
      node(
        "h3",
        "Evaluation ledger · " +
          currentHorizon +
          " (" +
          (ledgerData.data_status || "UNAVAILABLE") +
          ")",
      ),
    );
    const grid = node("div", "", "kpi-grid");
    grid.append(
      kpi("Evaluated samples", String(ledgerData.evaluated ?? 0)),
      kpi("Directional accuracy", pct(ledgerData.accuracy)),
      kpi("MAE", fixedNum(ledgerData.mae, 4)),
      kpi("RMSE", fixedNum(ledgerData.rmse, 4)),
      kpi("Brier score", fixedNum(ledgerData.brier, 4)),
    );
    box.append(grid);
    if (!ledgerData.evaluated) {
      box.append(
        node(
          "p",
          locale === "hinglish"
            ? "Is horizon ke liye abhi matured ledger outcomes nahi hain."
            : "No matured prediction outcomes have been evaluated in the ledger for this horizon yet.",
          "caption",
        ),
      );
    }
    return box;
  }

  function render() {
    host.replaceChildren();
    host.append(renderHorizonSelector());

    if (!context) {
      setBadge(badge, "UNAVAILABLE", "Select listing");
      host.append(
        node(
          "p",
          "Select a listing to inspect verified forecast horizons (1D, 5D, 20D, 60D) and evaluation metrics.",
          "state-box",
        ),
      );
      host.append(renderIntradayNote());
      const ledger = renderLedgerSummary();
      if (ledger) host.append(ledger);
      return;
    }

    const r = modelData?.models?.[currentHorizon];
    const wf = analysisData?.forecasts?.[currentHorizon];

    if (modelData && !modelData.abstained && r) {
      setBadge(badge, modelData.data_status || "HISTORICAL");
    } else if (modelData?.data_status === "HISTORICAL") {
      setBadge(badge, "HISTORICAL", "HISTORICAL · Abstained");
    } else if (analysisData?.data_status === "DEMO") {
      setBadge(badge, "DEMO");
    } else if (analysisData?.data_status) {
      setBadge(badge, analysisData.data_status);
    } else {
      setBadge(badge, "UNAVAILABLE", "Insufficient evidence");
    }

    if (modelData) {
      host.append(
        node(
          "p",
          label(modelData) +
            (modelData.version ? " · " + modelData.version : "") +
            (modelData.dataset ? " · dataset " + modelData.dataset.slice(0, 12) : ""),
          "caption",
        ),
      );
    } else if (analysisData) {
      host.append(node("p", label(analysisData), "caption"));
    }

    if (r) {
      const abstained = Boolean(r.abstained);
      const tBadge =
        !abstained && Number.isFinite(r.probability_up)
          ? trendBadge(r.probability_up >= 0.5 ? "up" : "down")
          : null;
      const grid = node("div", "", "kpi-grid");
      grid.append(
        kpi(
          "Signal",
          abstained ? "Abstained" : tBadge?.text || "—",
          abstained
            ? "Insufficient evidence"
            : "Up prob " + pct(r.probability_up),
        ),
        kpi(
          "Expected move",
          abstained ? "—" : pct(r.expected_return),
          abstained
            ? "Withheld"
            : "Downside " + pct(r.downside),
        ),
        kpi(
          "Confidence",
          abstained ? "—" : pct(r.confidence),
          abstained ? "Withheld" : "Uncertainty " + pct(r.uncertainty),
        ),
        kpi(
          "90% interval",
          abstained || !Array.isArray(r.interval90)
            ? "—"
            : r.interval90.map(pct).join(" to "),
          "Calibration residual bounds",
        ),
        kpi(
          "Model",
          r.selected || "—",
          "Seed " + (r.seed ?? "—"),
        ),
        kpi(
          "Freshness / Origins",
          modelData.source_timestamp || "—",
          "Independent " + (r.independent_origins ?? "—") +
            " · Drift z " +
            fixedNum(r.drift_z, 2),
        ),
      );
      host.append(grid);

      if (abstained && Array.isArray(r.reasons) && r.reasons.length) {
        const why = node("div", "", "state-box stale");
        why.append(
          node(
            "strong",
            locale === "hinglish"
              ? "Abstention ka kaaran (" + currentHorizon + "): "
              : "Why " + currentHorizon + " abstained: ",
          ),
        );
        const list = document.createElement("ul");
        list.style.margin = "6px 0 0";
        list.style.paddingLeft = "18px";
        for (const reason of r.reasons) {
          list.append(node("li", explainReason(reason, locale)));
        }
        why.append(list);
        host.append(why);
      }

      const holdout = renderMetricsBlock(
        currentHorizon + " · Holdout evaluation (vs baselines)",
        r.holdout,
      );
      if (holdout) host.append(holdout);

      const validation = renderMetricsBlock(
        currentHorizon + " · Validation selection metrics",
        r.validation,
      );
      if (validation) {
        const d = document.createElement("details");
        d.append(node("summary", currentHorizon + " · Validation split details"), validation);
        host.append(d);
      }

      if (Array.isArray(r.walk_forward) && r.walk_forward.length) {
        const wfDetails = document.createElement("details");
        wfDetails.append(
          node("summary", currentHorizon + " · Expanding walk-forward folds (" + r.walk_forward.length + ")"),
        );
        wfDetails.append(
          table(
            ["Fold", "n", "Accuracy", "Precision", "Recall", "F1", "MAE", "RMSE", "Brier", "Coverage"],
            r.walk_forward.map((f, i) =>
              f.abstained
                ? ["Fold " + (i + 1), "Abstained", "—", "—", "—", "—", "—", "—", "—", "—"]
                : [
                    "Fold " + (i + 1),
                    String(f.n ?? "—"),
                    pct(f.accuracy),
                    pct(f.precision),
                    pct(f.recall),
                    pct(f.f1),
                    fixedNum(f.mae, 4),
                    fixedNum(f.rmse, 4),
                    fixedNum(f.brier, 4),
                    pct(f.coverage),
                  ],
            ),
          ),
        );
        host.append(wfDetails);
      }

      const imp = renderImportance(r.importance);
      if (imp) host.append(imp);
    } else if (wf) {
      const abstained = Boolean(wf.abstained);
      const grid = node("div", "", "kpi-grid");
      grid.append(
        kpi("Technical signal", abstained ? "Abstained" : wf.direction || "—"),
        kpi("Confidence", pct(wf.confidence)),
        kpi("Uncertainty", pct(wf.uncertainty)),
        kpi("Walk-forward accuracy", pct(wf.walk_forward?.accuracy)),
        kpi(
          "Sample size",
          (wf.walk_forward?.correct ?? 0) + " / " + (wf.walk_forward?.evaluated ?? 0),
        ),
      );
      host.append(grid);
      if (abstained && wf.reason) {
        host.append(
          node(
            "p",
            explainReason(wf.reason, locale),
            "state-box stale",
          ),
        );
      }
      host.append(
        node(
          "p",
          modelData?.reason
            ? "ML registry: " + modelData.reason
            : "No promoted ML model output is available for " + currentHorizon + ".",
          "caption",
        ),
      );
    } else {
      const msg =
        modelData?.reason ||
        (context.sourceType === "demo"
          ? "DEMO fixtures do not include trained ML models for " + currentHorizon + ". Connect to a private historical archive after training."
          : "No verified ML model output is available for " + currentHorizon + ".");
      host.append(node("p", msg, "state-box"));
    }

    host.append(renderIntradayNote());
    const ledger = renderLedgerSummary();
    if (ledger) host.append(ledger);
  }

  async function loadLedger(horizon = currentHorizon) {
    try {
      const data = await api("accuracy?horizon=" + encodeURIComponent(horizon));
      ledgerData = data;
    } catch {
      ledgerData = null;
    }
    if (host.isConnected) render();
  }

  async function loadForListing(item, hasToken) {
    const id = ++generation;
    context = item;
    modelData = null;
    analysisData = null;
    if (!item) {
      render();
      return;
    }
    render();
    if (hasToken && item.sourceType !== "demo") {
      try {
        const m = await api(
          "securities/" +
            encodeURIComponent(item.isin) +
            "/models?exchange=" +
            encodeURIComponent(item.exchange),
        );
        if (id !== generation) return;
        modelData = m;
      } catch {
        if (id !== generation) return;
        modelData = { data_status: "UNAVAILABLE", abstained: true, reason: "Model archive unavailable" };
      }
    }
    loadLedger(currentHorizon);
    render();
  }

  loadLedger(currentHorizon);

  return {
    setHorizon(h) {
      if (["1D", "5D", "20D", "60D"].includes(h)) {
        currentHorizon = h;
        loadLedger(h);
        render();
      }
    },
    setAnalysis(data) {
      analysisData = data;
      render();
    },
    setModels(data) {
      modelData = data;
      render();
    },
    loadForListing,
    reset() {
      generation++;
      context = null;
      modelData = null;
      analysisData = null;
      render();
    },
  };
}
