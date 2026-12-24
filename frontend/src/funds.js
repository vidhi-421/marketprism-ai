import { label, noteText, pct, setBadge } from "./model.js";
import { rupees } from "./risk.js";

function node(tag, text = "", cls = "") {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  return n;
}

function facts(rows) {
  const grid = node("dl", "", "plan-facts");
  for (const [k, v] of rows) {
    const pair = node("div");
    pair.append(node("dt", k), node("dd", v ?? "Unavailable"));
    grid.append(pair);
  }
  return grid;
}

function schemeCard(s, api) {
  const card = node("article", "", "fund-card");
  card.append(
    node("h3", s.scheme_name),
    node("p", s.amc + " · " + s.plan + " · " + s.option + " · " + s.category),
    node("p", label(s), "caption"),
  );
  const pctOpt = (n) => (n == null ? "Unavailable" : n + "%");
  card.append(
    facts([
      ["Riskometer", (s.riskometer || "—").replaceAll("_", " ")],
      ["Expense ratio", pctOpt(s.expense_ratio_percent)],
      ["AUM", rupees(s.aum_inr)],
      ["Exit load", s.exit_load || "—"],
      ["Min SIP", rupees(s.minimum_sip_inr)],
      ["Min lump sum", rupees(s.minimum_lump_sum_inr)],
      ["1Y return", pctOpt(s.return_1y_percent)],
      ["3Y return", pctOpt(s.return_3y_percent)],
      ["5Y return", pctOpt(s.return_5y_percent)],
    ]),
  );
  if (s.option === "growth") {
    const form = document.createElement("form");
    const result = node("div");
    for (const [name, caption] of [
      ["monthly", "Hypothetical monthly SIP (₹)"],
      ["lump_sum", "Optional lump sum (₹)"],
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
    form.append(node("button", "Analyze NAV"));
    let reqId = 0;
    form.onsubmit = async (e) => {
      e.preventDefault();
      const id = ++reqId;
      const fd = new FormData(form);
      result.replaceChildren(node("p", "Loading historical NAV…", "caption"));
      try {
        const d = await api(
          "mutual-funds/" + encodeURIComponent(s.scheme_id) + "/history",
          {
            monthly: Number(fd.get("monthly")),
            lump_sum: Number(fd.get("lump_sum")) || null,
            goal: Number(fd.get("goal")) || null,
          },
        );
        if (id !== reqId) return;
        result.replaceChildren(node("p", label(d), "caption"));
        if (d.abstained) return;
        const sip = d.hypothetical_sip;
        const rows = [
          ["CAGR", pct(d.cagr)],
          ["Benchmark CAGR", pct(d.benchmark_cagr)],
          ["Rolling 1Y (latest)", pct(d.rolling_1y?.latest)],
          ["Volatility", pct(d.volatility)],
          ["Max drawdown", pct(d.maximum_drawdown)],
          ["SIP contributions", rupees(sip.paid)],
          ["SIP ending value", rupees(sip.ending_value)],
          ["SIP goal reached", sip.goal_first_reached || "—"],
        ];
        if (d.hypothetical_lump_sum) {
          rows.push(
            ["Lump sum paid", rupees(d.hypothetical_lump_sum.paid)],
            ["Lump sum value", rupees(d.hypothetical_lump_sum.ending_value)],
            ["Lump sum return", pct(d.hypothetical_lump_sum.absolute_return)],
          );
        }
        result.append(facts(rows));
      } catch {
        if (id === reqId)
          result.replaceChildren(
            node("p", "NAV history unavailable for this scheme.", "state-box error"),
          );
      }
    };
    card.append(form, result);
  }
  return card;
}

export function FundsAnalyticsPanel(host, badge, api) {
  let connected = false;
  let generation = 0;

  async function load() {
    const id = ++generation;
    host.replaceChildren();
    if (!connected) {
      setBadge(badge, "UNAVAILABLE", "Private access");
      host.append(
        node(
          "p",
          "Connect with private access to browse verified mutual-fund snapshots, compare costs and Riskometer bands, and run historical NAV / SIP analytics.",
          "state-box",
        ),
      );
      return;
    }
    setBadge(badge, "HISTORICAL", "Loading");
    host.append(node("p", "Checking authorised mutual-fund snapshot…", "state-box"));
    try {
      const data = await api("mutual-funds");
      if (id !== generation) return;
      host.replaceChildren();
      if (data.abstained || !Array.isArray(data.schemes) || !data.schemes.length) {
        setBadge(badge, "UNAVAILABLE", "Unavailable");
        host.append(
          node(
            "p",
            (data.message ||
              "Mutual-fund data unavailable: connect an authorised source or import a verified file.") +
              noteText(data),
            "state-box",
          ),
        );
        return;
      }
      setBadge(badge, data.data_status || "HISTORICAL");
      host.append(node("p", label(data) + noteText(data), "caption"));
      const picker = node("div", "", "fund-select");
      const cards = node("div", "", "funds");
      const selectors = [];
      for (const title of ["First scheme", "Second scheme (optional)"]) {
        const wrap = node("label", title);
        const sel = document.createElement("select");
        sel.add(new Option("Choose scheme", ""));
        for (const s of data.schemes) {
          sel.add(
            new Option(
              s.scheme_name + " · " + s.plan + " · " + s.option,
              s.scheme_id,
            ),
          );
        }
        selectors.push(sel);
        wrap.append(sel);
        picker.append(wrap);
      }
      let compareId = 0;
      const update = async () => {
        const req = ++compareId;
        cards.replaceChildren();
        const ids = selectors.map((x) => x.value).filter(Boolean);
        if (!ids.length) {
          cards.append(schemeCard(data.schemes[0], api));
          return;
        }
        if (new Set(ids).size !== ids.length) {
          cards.append(node("p", "Choose two different schemes to compare.", "state-box"));
          return;
        }
        cards.append(node("p", "Loading scheme details…", "caption"));
        try {
          const details = await (ids.length === 1
            ? api("mutual-funds/" + encodeURIComponent(ids[0]))
            : api("mutual-funds/compare", { scheme_ids: ids }));
          if (req !== compareId) return;
          cards.replaceChildren();
          for (const item of details.schemes || []) {
            cards.append(schemeCard(item, api));
          }
        } catch {
          if (req === compareId)
            cards.replaceChildren(
              node("p", "Fund details unavailable.", "state-box error"),
            );
        }
      };
      for (const s of selectors) s.onchange = update;
      selectors[0].value = data.schemes[0].scheme_id;
      host.append(picker, cards);
      update();
    } catch {
      if (id !== generation) return;
      setBadge(badge, "UNAVAILABLE", "Unavailable");
      host.replaceChildren(
        node(
          "p",
          "Mutual-fund data unavailable: connect an authorised source or import a verified file.",
          "state-box error",
        ),
      );
    }
  }

  load();
  return {
    connect(isConnected) {
      connected = Boolean(isConnected);
      load();
    },
    reload: load,
  };
}

