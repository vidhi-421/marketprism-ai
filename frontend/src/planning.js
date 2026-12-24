import {
  rupees,
  ImpactSimulator,
  RiskGuidancePanel,
  EvidenceStatus,
} from "./risk.js";
import { noteText, label, pct, query } from "./model.js";

const disclosure =
  "Educational research guidance only. Not personalised investment advice.";
const paused = "Do not allocate currently.";
function node(tag, text = "", cls = "") {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  return n;
}
function button(text, action) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = text;
  b.onclick = action;
  return b;
}
function status() {
  const n = node("p");
  n.setAttribute("role", "status");
  return n;
}
function facts(rows) {
  const grid = node("dl", "", "plan-facts");
  for (const [key, value] of rows) {
    const pair = node("div");
    pair.append(node("dt", key), node("dd", value ?? "Unavailable"));
    grid.append(pair);
  }
  return grid;
}
/** @type {[string, [string,string][]][]} */
const sections = [
  [
    "Monthly cash flow",
    [
      ["monthly_income", "Monthly take-home income (₹)"],
      ["monthly_expenses", "Expenses excluding EMI (₹)"],
      ["emi", "EMI and debt payments (₹)"],
      ["monthly_investable", "Monthly investable amount (₹)"],
    ],
  ],
  [
    "Reserves and goal",
    [
      [
        "savings",
        "Savings including investments, excluding emergency fund (₹)",
      ],
      ["liabilities_due", "Other liabilities due now, excluding EMI (₹)"],
      ["emergency_fund", "Emergency fund (₹)"],
      ["financial_goal", "Financial goal"],
      ["goal_remaining", "Amount still needed (₹)"],
      ["timeline_months", "Months to goal"],
    ],
  ],
  [
    "Risk and exposure",
    [
      ["risk_preference", "Risk preference"],
      ["loss_budget_percent", "Acceptable loss (% of savings)"],
      ["stock_exposure", "Stock exposure (%)"],
      ["mutual_fund_exposure", "Mutual-fund exposure (%)"],
      ["sector_exposure", "Largest sector exposure (%)"],
    ],
  ],
];
export function FinancialProfileForm() {
  const form = document.createElement("form");
  form.autocomplete = "off";
  for (const [title, fields] of sections) {
    const group = node("fieldset");
    group.append(node("legend", title));
    for (const [key, caption] of fields) {
      const wrap = node("label", caption);
      const select = key === "risk_preference" || key === "financial_goal";
      if (select) {
        const box = document.createElement("select");
        box.name = key;
        box.required = true;
        box.add(new Option("Choose…", ""));
        for (const v of key === "risk_preference"
          ? ["conservative", "balanced", "aggressive"]
          : ["Education", "Home", "Retirement", "Long-term savings", "Other"]) {
          box.add(new Option(v[0].toUpperCase() + v.slice(1), v));
        }
        wrap.append(box);
      } else {
        const months = key === "timeline_months";
        const input = document.createElement("input");
        Object.assign(input, {
          type: "number",
          name: key,
          required: key !== "liabilities_due",
          min: months ? "1" : key === "loss_budget_percent" ? "0.01" : "0",
          max: months
            ? "1200"
            : key.includes("exposure") || key.includes("percent")
              ? "100"
              : "1000000000000",
          step: months ? "1" : "0.01",
        });
        wrap.append(input);
      }
      group.append(wrap);
    }
    form.append(group);
  }
  form.append(node("button", "Assess readiness"));
  return form;
}
export function ReadinessSummary(a) {
  const box = node("div", "", "readiness");
  box.append(
    node("h3", "Financial readiness"),
    node("h2", a.readiness),
    node("p", a.guidance, a.ready ? "" : "caution"),
  );
  box.append(
    facts([
      ["Monthly surplus", rupees(a.monthly_surplus)],
      ["Debt / income", pct(a.debt_to_income)],
      ["Reserve target", rupees(a.emergency_target)],
      ["Reserve gap", rupees(a.emergency_gap)],
      ["Monthly goal contribution", rupees(a.goal_monthly_contribution)],
      ["Monthly goal shortfall", rupees(a.goal_shortfall)],
      ["Hypothetical monthly ceiling", rupees(a.maximum_monthly_allocation)],
      ["Maximum acceptable loss", rupees(a.loss_budget_inr)],
    ]),
  );
  if (a.stress) {
    box.append(
      facts([
        [
          "Reserve coverage",
          a.emergency_coverage_months == null
            ? "Unavailable"
            : a.emergency_coverage_months.toFixed(1) + " months",
        ],
        ["Remaining liquid savings", rupees(a.remaining_liquid_savings)],
        ["Loss capacity", rupees(a.risk_capacity_inr)],
      ]),
    );
    for (const warning of a.information_warnings)
      box.append(node("p", warning, "caution"));
    const stress = node("details");
    stress.append(
      node("summary", "Goal impact of hypothetical declines"),
      node(
        "p",
        "Loss on one monthly allocation and extra monthly savings to replace it by the goal date, assuming no growth.",
      ),
      facts(
        a.stress.map((r) => [
          pct(r.decline),
          rupees(r.loss_inr) +
            " · " +
            rupees(r.goal_extra_per_month) +
            "/month" +
            (r.exceeds_budget ? " · Above loss budget" : ""),
        ]),
      ),
    );
    box.append(stress);
  }
  if (a.debt_warning)
    box.append(
      node("p", "Debt first · Review EMI and debt payments.", "caution"),
    );
  if (a.liquidity_warning)
    box.append(
      node(
        "p",
        "Liquidity warning · Protect cash for essential and near-term needs.",
        "caution",
      ),
    );
  if (a.sector_warning)
    box.append(
      node(
        "p",
        "Concentration warning · Existing or hypothetical same-sector exposure exceeds 25%.",
        "caution",
      ),
    );
  box.append(
    node(
      "p",
      "This is a hypothetical scenario. The goal calculation assumes no growth. The ceiling is shared across the comparison, not a separate amount per asset.",
    ),
  );
  return box;
}
export function HinglishExplanation(a) {
  const box = node("div");
  const message = node("p", a.english + noteText(a, "english"));
  const toggle = button("Hinglish", () => {
    const hindi = toggle.textContent === "Hinglish";
    message.textContent = hindi
      ? a.hinglish + noteText(a, "hinglish")
      : a.english + noteText(a, "english");
    message.lang = hindi ? "hi-Latn" : "en";
    toggle.textContent = hindi ? "English" : "Hinglish";
  });
  box.append(toggle, message);
  return box;
}
export function StocksVsMutualFundsTabs(render) {
  const tabs = node("div", "", "tabs");
  for (const name of ["Stocks", "Mutual funds"]) {
    const b = button(name, () => {
      for (const item of tabs.children)
        item.setAttribute("aria-pressed", String(item === b));
      render(name);
    });
    b.setAttribute("aria-pressed", String(name === "Stocks"));
    tabs.append(b);
  }
  return tabs;
}
export function suitability(a, record, preference) {
  if (!a.ready) return paused;
  if (!record || record.abstained) return "Insufficient evidence";
  return record.suitability?.[preference] || "Insufficient evidence";
}

export async function StockResearchComparison(box, api, profile, a, security) {
  box.append(
    node("h3", "Stock research"),
    node(
      "p",
      "Single-company exposure · Review the financial statements, candle patterns, historical results and announcements in stock analysis below.",
    ),
  );
  if (!security || security.date) {
    box.append(
      node(
        "p",
        security
          ? "Return to Latest for a current comparison."
          : "Choose an NSE or BSE listing in the directory below.",
      ),
    );
    return;
  }
  const { isin, exchange, name } = security;
  const state = status();
  state.textContent = "Checking stock evidence…";
  box.append(state);
  try {
    const record = await api(
      "planning/compare/" +
        encodeURIComponent(isin) +
        "?" +
        query({ exchange }),
    );
    if (!box.isConnected) return;
    state.textContent = name + " · 1D comparison · " + label(record);
    box.append(node("strong", suitability(a, record, profile.risk_preference)));
    if (!record.risk) return;
    if (!a.ready) {
      box.append(EvidenceStatus(record.risk));
      return;
    }
    box.append(
      node(
        "p",
        "Hypothetical stress test at the monthly ceiling, assuming the entire amount increases your largest sector. A smaller Kelly range can apply.",
      ),
    );
    const risk = node("div");
    box.append(risk);
    RiskGuidancePanel(risk, api, isin, exchange, undefined, {
      capital: profile.savings,
      limit: a.maximum_monthly_allocation,
      sector: profile.sector_exposure,
      budget: profile.loss_budget_percent,
    });
  } catch {
    state.textContent = "Insufficient evidence · Stock comparison unavailable.";
  }
}

function fundCard(s, p, a, api) {
  const card = node("article", "", "fund-card");
  card.append(
    node("h3", s.scheme_name),
    node("p", s.amc + " · " + s.plan + " · " + s.option + " · " + s.category),
    node("strong", suitability(a, s, p.risk_preference)),
    node("p", label(s)),
  );
  const percent = (n) => (n == null ? "Unavailable" : n + "%");
  card.append(
    facts([
      ["Riskometer", s.riskometer.replaceAll("_", " ")],
      ["Expense ratio", percent(s.expense_ratio_percent)],
      ["AUM", rupees(s.aum_inr)],
      ["Exit load", s.exit_load],
      ["Minimum SIP", rupees(s.minimum_sip_inr)],
      ["Minimum lump sum", rupees(s.minimum_lump_sum_inr)],
      ...["1", "3", "5"].map((y) => [
        y + "Y historical return",
        percent(s["return_" + y + "y_percent"]),
      ]),
    ]),
  );
  if (a.ready && s.minimum_sip_inr > a.maximum_monthly_allocation)
    card.append(
      node(
        "p",
        "Minimum SIP exceeds your hypothetical monthly ceiling.",
        "caution",
      ),
    );
  for (const [name, weights] of [
    ["Holdings", s.holdings],
    ["Sector exposure", s.sector_exposure],
  ]) {
    const more = node("details");
    more.append(node("summary", name));
    for (const [key, n] of Object.entries(weights))
      more.append(
        node(
          "p",
          key + " · " + percent(n),
          name === "Sector exposure" && n > 25 ? "caution" : "",
        ),
      );
    if (!Object.keys(weights).length) more.append(node("p", "Unavailable"));
    card.append(more);
  }
  if (s.option === "growth") {
    const form = document.createElement("form");
    const result = node("div");
    for (const [name, caption] of [
      ["monthly", "Hypothetical monthly SIP (₹)"],
      ["goal", "Optional goal (₹)"],
    ]) {
      const wrap = node("label", caption);
      const input = document.createElement("input");
      Object.assign(input, {
        name,
        type: "number",
        min: "0.01",
        step: "0.01",
        required: name === "monthly",
        autocomplete: "off",
      });
      wrap.append(input);
      form.append(wrap);
    }
    form.append(node("button", "Compare historical NAV"));
    let generation = 0;
    form.oninput = () => {
      generation++;
      result.replaceChildren();
    };
    form.onsubmit = async (e) => {
      e.preventDefault();
      const id = ++generation;
      const params = new FormData(form);
      result.textContent = "Checking NAV history…";
      try {
        const d = await api(
          "mutual-funds/" + encodeURIComponent(s.scheme_id) + "/history",
          {
            monthly: Number(params.get("monthly")),
            goal: Number(params.get("goal")) || null,
          },
        );
        if (id !== generation) return;
        result.textContent = label(d);
        if (d.abstained) return;
        const sip = d.hypothetical_sip;
        result.append(
          facts([
            ["CAGR", pct(d.cagr)],
            ["Benchmark CAGR", pct(d.benchmark_cagr)],
            ["Latest rolling year", pct(d.rolling_1y?.latest)],
            ["Annualised volatility", pct(d.volatility)],
            ["Maximum drawdown", pct(d.maximum_drawdown)],
            ["Hypothetical contributions", rupees(sip.paid)],
            ["Ending value", rupees(sip.ending_value)],
            ["First goal date", sip.goal_first_reached || "—"],
            ["Months at zero growth", sip.months_without_growth ?? "—"],
          ]),
        );
      } catch {
        if (id === generation) result.textContent = "NAV history unavailable.";
      }
    };
    card.append(form, result);
  }
  return card;
}
export async function MutualFundResearchComparison(box, api, p, a) {
  const state = status();
  state.textContent = "Checking authorised fund evidence…";
  box.append(
    node("h3", "Mutual-fund research"),
    node(
      "p",
      "Compare portfolio spread, Riskometer, costs and liquidity. Stock Kelly estimates do not apply to funds.",
    ),
    state,
  );
  try {
    const data = await api("mutual-funds");
    if (data.abstained) {
      state.textContent = data.message + noteText(data);
      return;
    }
    state.textContent = label(data) + noteText(data);
    const picker = node("div", "", "fund-select"),
      cards = node("div", "", "funds");
    const selectors = [];
    for (const title of ["First scheme", "Second scheme (optional)"]) {
      const wrap = node("label", title);
      const select = document.createElement("select");
      select.add(new Option("Choose scheme", ""));
      for (const s of data.schemes)
        select.add(
          new Option(
            s.scheme_name + " · " + s.plan + " · " + s.option,
            s.scheme_id,
          ),
        );
      selectors.push(select);
      wrap.append(select);
      picker.append(wrap);
    }
    let id = 0;
    const update = async () => {
      const request = ++id;
      cards.replaceChildren();
      const ids = selectors.map((x) => x.value).filter(Boolean);
      if (!ids.length || new Set(ids).size !== ids.length) {
        state.textContent = "Choose one or two different schemes.";
        return;
      }
      state.textContent = "Loading scheme details…";
      try {
        const details = await (ids.length === 1
          ? api("mutual-funds/" + encodeURIComponent(ids[0]))
          : api("mutual-funds/compare", { scheme_ids: ids }));
        if (id !== request) return;
        state.textContent =
          (details.message || label(details)) + noteText(details);
        for (const item of details.schemes)
          cards.append(fundCard(item, p, a, api));
      } catch {
        if (id === request) state.textContent = "Fund details unavailable.";
      }
    };
    for (const selector of selectors) selector.onchange = update;
    box.append(picker, cards);
  } catch {
    state.textContent =
      "Mutual-fund data unavailable: connect an authorised source or import a verified file.";
  }
}

export function PlanningGuide(host, api, onChange) {
  let generation = 0,
    selection = null,
    assessment,
    profile,
    refresh;
  function connect(enabled) {
    generation++;
    assessment = profile = refresh = selection = null;
    host.replaceChildren();
    if (!enabled) {
      host.append(
        node(
          "p",
          "Connect with private access to check readiness and compare research options.",
        ),
        node("p", disclosure),
      );
      return;
    }
    const details = node("details");
    details.open = true;
    const form = FinancialProfileForm(),
      state = status(),
      output = node("div");
    const clear = button("Clear profile", () => {
      connect(true);
      onChange();
    });
    form.append(clear);
    details.append(
      node("summary", "Financial profile · session only"),
      node(
        "p",
        "Enter zero where applicable. Use savings outside your emergency reserve as the capital base for all exposures. Values are processed for this assessment only.",
      ),
      form,
    );
    host.append(details, state, output, node("p", disclosure, "guide-note"));
    const assumptions = node("p", "Checking private access…");
    details.insertBefore(assumptions, form);
    form.hidden = true;
    api("planning/profile")
      .then((info) => {
        if (!details.isConnected) return;
        const r = info.rules;
        assumptions.textContent =
          "Illustrative checks · " +
          r.reserve_months +
          " months of expenses and debt payments in reserve, debt warning at " +
          r.debt_warning_percent +
          "% of income, minimum timeline " +
          r.minimum_timeline_months +
          " months. The monthly ceiling is capped at " +
          r.allocation_cap_percent +
          "% of savings and tested against a hypothetical 10% decline.";
        form.hidden = false;
      })
      .catch(() => {
        assumptions.textContent =
          "Profile unavailable. Reconnect with private access.";
      });
    form.oninput = () => {
      generation++;
      const had = Boolean(assessment);
      assessment = refresh = profile = null;
      output.replaceChildren();
      state.textContent = "";
      if (had) onChange();
    };
    form.onsubmit = async (event) => {
      event.preventDefault();
      const id = ++generation;
      const body = Object.fromEntries(
        [...new FormData(form)]
          .filter(([, v]) => v !== "")
          .map(([k, v]) => [
            k,
            k === "risk_preference" || k === "financial_goal" ? v : Number(v),
          ]),
      );
      if (
        Number(body.stock_exposure) + Number(body.mutual_fund_exposure) >
        100
      ) {
        state.textContent =
          "Stock and mutual-fund exposure together cannot exceed 100%.";
        return;
      }
      state.textContent = "Calculating readiness…";
      try {
        const data = await api("planning/assessment", body);
        if (id !== generation) return;
        assessment = data;
        profile = {
          risk_preference: body.risk_preference,
          savings: body.savings,
          sector_exposure: body.sector_exposure,
          loss_budget_percent: body.loss_budget_percent,
        };
        details.open = false;
        state.textContent = "";
        const area = node("div");
        let tab = "Stocks";
        refresh = () => {
          const box = node("div");
          area.replaceChildren(box);
          if (tab === "Stocks")
            StockResearchComparison(box, api, profile, data, selection);
          else MutualFundResearchComparison(box, api, profile, data);
        };
        output.replaceChildren(
          ReadinessSummary(data),
          node(
            "p",
            "Research filters · " +
              body.risk_preference +
              " preference. " +
              {
                conservative:
                  "Compare lower Riskometer bands first. Individual stocks can concentrate risk even with low recent volatility.",
                balanced:
                  "Compare moderate or lower fund risk with low or medium stock volatility.",
                aggressive:
                  "Review all risk bands, including downside and concentration. A wider screen does not raise the allocation cap.",
              }[String(body.risk_preference)] +
              " These screens use different measures.",
          ),
          StocksVsMutualFundsTabs((name) => {
            tab = name;
            refresh();
          }),
          area,
        );
        if (data.scenario) {
          const more = node("details", "", "monthly-impact");
          more.append(
            node("summary", "Monthly ceiling · hypothetical decline impact"),
            ImpactSimulator(data),
          );
          output.append(more);
        }
        output.append(HinglishExplanation(data));
        onChange();
        refresh();
      } catch {
        if (id === generation)
          state.textContent =
            "Assessment unavailable. Check your inputs and private access.";
      }
    };
  }
  connect(false);
  return {
    active: () => Boolean(assessment),
    connect,
    choose(item) {
      selection = item;
      refresh?.();
    },
  };
}
