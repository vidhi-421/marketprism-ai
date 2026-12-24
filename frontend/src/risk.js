import { noteText, label, query } from "./model.js";
const percent = new Intl.NumberFormat("en-IN", {
  style: "percent",
  minimumFractionDigits: 1,
  maximumFractionDigits: 3,
});
function pct(rate) {
  if (!Number.isFinite(rate)) return "—";
  return rate > 0 && rate < 0.00001 ? "<0.001%" : percent.format(rate);
}
const money = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
});
export const rupees = (n) => (Number.isFinite(n) ? money.format(n) : "—");
export function impactRows(scenario) {
  const rows = scenario.at_stop
    ? [scenario.at_stop, ...scenario.declines]
    : scenario.declines;
  return [...rows, ...(scenario.stress || [])].map((x) => [
    (x === scenario.at_stop ? "Reference · " : "") + pct(x.decline),
    rupees(x.loss_inr),
    pct(x.portfolio_loss),
  ]);
}
export function rangeText(k) {
  if (!k) return "Unavailable";
  return (
    "0% – " +
    pct(k.allocation_max) +
    (k.allocation_max_inr == null
      ? ""
      : " · up to " + rupees(k.allocation_max_inr))
  );
}
export function inputs(form, options) {
  const fields = new FormData(form);
  const body = {
    ...options,
    capital: Number(fields.get("capital")),
    fraction: fields.get("fraction"),
    loss_budget: Number(fields.get("budget")) / 100,
  };
  if (fields.get("allocation"))
    body.allocation = Number(fields.get("allocation"));
  if (fields.get("sector"))
    body.sector_exposure = Number(fields.get("sector")) / 100;
  return body;
}
function node(tag, text = "", className = "") {
  const n = document.createElement(tag);
  n.className = className;
  n.textContent = text;
  return n;
}
function facts(rows) {
  const list = node("dl");
  for (const [name, value] of rows) {
    list.append(node("dt", name), node("dd", value));
  }
  return list;
}
function field(title, name, value = "", options = {}) {
  const wrap = node("label", title);
  const input = document.createElement("input");
  Object.assign(input, {
    type: "number",
    min: "0.01",
    step: "any",
    name,
    value,
    ...options,
  });
  wrap.append(input);
  return wrap;
}
function select(title, name, choices) {
  const wrap = node("label", title);
  const box = document.createElement("select");
  box.name = name;
  for (const [value, text] of choices) box.add(new Option(text, value));
  wrap.append(box);
  return wrap;
}
export function EvidenceStatus(data) {
  const block = node("div");
  block.append(node("h3", "Historical evidence"));
  const badge = node("strong", data.risk_level, "badge");
  badge.dataset.level = data.risk_level;
  block.append(
    badge,
    node("p", label({ ...data, reason: data.reason?.replaceAll("_", " ") })),
  );
  if (data.as_of)
    block.append(
      node("p", "Replay through " + data.as_of + " · Historical simulation"),
    );
  block.append(
    facts([
      [
        "Data age at analysis",
        data.freshness_days == null ? "—" : data.freshness_days + " days",
      ],
      ["Forecast horizon", data.horizon],
      ["Direction", data.direction || "—"],
      ["Model confidence", pct(data.confidence)],
      ["Matched outcomes", String(data.outcomes)],
    ]),
  );
  return block;
}
export function KellyCalculator(data) {
  const block = node("div");
  const evidence = data.evidence;
  block.append(node("h3", "Fractional Kelly"));
  if (!evidence) {
    block.append(node("p", data.kelly_message));
    return block;
  }
  block.append(
    node(
      "p",
      "Read-only historical inputs. Win rate counts positive close-to-close moves for this horizon and direction. Model confidence is separate.",
    ),
  );
  const fields = node("div", "", "risk-inputs");
  for (const [title, rate] of [
    ["Historical win probability", evidence.win_probability],
    ["Average winning return", evidence.average_win],
    ["Average losing return (magnitude)", evidence.average_loss],
  ]) {
    fields.append(
      field(title, "", pct(rate), { type: "text", readOnly: true }),
    );
  }
  block.append(fields);
  return block;
}
export function ImpactSimulator(data) {
  const block = node("div");
  const s = data.scenario;
  if (!s) return block;
  block.append(node("h3", "Hypothetical portfolio impact"));
  const table = document.createElement("table");
  const header = table.createTHead().insertRow();
  for (const h of ["Decline", "Loss", "Capital lost"])
    header.append(node("th", h));
  const body = table.createTBody();
  for (const values of impactRows(s)) {
    const tr = body.insertRow();
    for (const value of values) tr.append(node("td", value));
  }
  const scroll = node("div", "", "risk-table");
  scroll.append(table);
  block.append(scroll);
  if (s.sector_after != null)
    block.append(
      node("p", "Combined sector exposure · " + pct(s.sector_after)),
    );
  if (s.concentration_warning)
    block.append(
      node(
        "p",
        "Concentration warning · More than 25% of capital would be in one sector.",
        "warning",
      ),
    );
  if (
    s.at_stop &&
    data.kelly &&
    s.at_stop.portfolio_loss > data.kelly.loss_budget
  )
    block.append(
      node("p", "Reference loss exceeds the selected loss budget.", "warning"),
    );
  return block;
}
function guidance(data) {
  const block = node("div");
  block.append(node("h3", "Educational guidance"));
  if (!data.abstained) {
    const k = data.kelly;
    block.append(
      facts([
        ["Stop-loss reference", rupees(data.stop_loss_reference)],
        ["Estimated downside", pct(data.estimated_downside)],
        ["Risk / reward", "1 : " + data.reward_per_risk.toFixed(2)],
        ["Educational allocation range", rangeText(k)],
        [
          "Maximum acceptable loss",
          pct(k.loss_budget) +
            (k.maximum_acceptable_loss_inr == null
              ? " of capital"
              : " · " + rupees(k.maximum_acceptable_loss_inr)),
        ],
      ]),
    );
    block.append(
      node(
        "p",
        "Risk / reward compares two average true ranges (ATR) of downside with the historical average gain. Allocation is capped at 5%.",
      ),
    );
  }
  block.append(
    node("p", "English · " + data.english),
    node("p", "Hinglish · " + data.hinglish),
  );
  if (data.explanation) block.append(node("p", "Explanation" + noteText(data)));
  return block;
}
export function RiskGuidancePanel(
  host,
  api,
  isin,
  exchange,
  asOf,
  plan = null,
) {
  const panel = node("article", "", "risk");
  panel.setAttribute("aria-label", "Risk & Guidance");
  host.replaceChildren(panel);
  const picker = select("Forecast horizon (1D/5D/20D ATR)", "horizon", [
    ["1D", "1 day"],
    ["5D", "5 days"],
    ["20D", "20 days"],
  ]);
  const horizon = picker.querySelector("select");
  const status = node("p");
  status.setAttribute("role", "status");
  const evidence = node("div"),
    results = node("div");
  const form = document.createElement("form");
  form.autocomplete = "off";
  form.hidden = true;
  const fields = node("div", "", "risk-inputs");
  const fraction = select("Kelly fraction", "fraction", [
    ["quarter", "Quarter-Kelly"],
    ["half", "Half-Kelly"],
  ]);
  fields.append(
    field("Total capital (₹)", "capital", "", {
      required: true,
      max: "10000000000000",
    }),
    field("Hypothetical allocation (₹)", "allocation"),
    field("Existing same-sector exposure (%) · optional", "sector", "", {
      min: "0",
      max: "100",
    }),
    field("Acceptable loss budget (%)", "budget", "1", {
      required: true,
      max: "100",
    }),
    fraction,
  );
  form.append(
    node("h3", "Hypothetical scenario"),
    fields,
    node("button", "Calculate impact"),
  );
  if (plan) {
    for (const [name, value] of Object.entries({
      capital: plan.capital,
      allocation: plan.limit,
      sector: plan.sector,
      budget: plan.budget,
    })) {
      const input = /** @type {HTMLInputElement} */ (
        form.elements.namedItem(name)
      );
      input.defaultValue = String(value);
      input.value = input.defaultValue;
      input.readOnly = name !== "allocation";
    }
  }
  panel.append(
    node("h2", "Risk & Guidance"),
    picker,
    status,
    evidence,
    form,
    results,
    node(
      "p",
      "Educational risk guidance only. Not personalised investment advice.",
      "disclaimer",
    ),
  );
  let generation = 0;
  async function load(post) {
    const id = ++generation;
    const options = { exchange, horizon: horizon.value, as_of: asOf };
    status.textContent = "Checking evidence…";
    results.replaceChildren();
    if (!post) {
      form.hidden = true;
      evidence.replaceChildren();
    }
    try {
      const path = "securities/" + encodeURIComponent(isin) + "/risk-guidance";
      const data = await api(
        post ? path : path + "?" + query(options),
        post ? inputs(form, options) : undefined,
      );
      if (id !== generation || !panel.isConnected) return;
      if (plan && data.kelly) {
        const k = data.kelly;
        k.allocation_max_inr = Math.min(k.allocation_max_inr, plan.limit);
        k.allocation_max = k.allocation_max_inr / plan.capital;
      }
      status.textContent = "";
      evidence.replaceChildren(EvidenceStatus(data), KellyCalculator(data));
      results.replaceChildren(guidance(data), ImpactSimulator(data));
      form.hidden = false;
      fraction.hidden = data.abstained;
    } catch {
      if (id !== generation) return;
      status.textContent = post
        ? "Check the amounts. Allocation and existing sector exposure must fit within capital."
        : "Insufficient evidence · Risk guidance unavailable.";
    }
  }
  form.oninput = () => {
    generation++;
    results.replaceChildren();
    status.textContent = "Recalculate to update the scenario.";
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    load(true);
  };
  horizon.onchange = () => {
    form.reset();
    load(Boolean(plan));
  };
  load(Boolean(plan));
}
