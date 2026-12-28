import { setBadge } from "./model.js";

function node(tag, text = "", cls = "") {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  return n;
}

const workflows = [
  ["morning-market-summary", "Morning market briefing", "Schedule · 09:00 IST (inactive)"],
  ["evening-market-summary", "Evening summary", "Schedule · 16:00 IST (inactive)"],
  ["watchlist-event", "Price movement alert", "Workflow trigger (inactive)"],
  ["forecast-update", "Forecast update", "Workflow trigger (inactive)"],
  ["news-event", "Breaking news alert", "Workflow trigger (inactive)"],
  ["prediction-evaluation-completed", "Prediction evaluation", "Workflow trigger (inactive)"],
];

export function SystemPanel(host, badge, api) {
  function kpi(title, value, sub = "") {
    const box = node("div", "", "kpi");
    box.append(node("span", title), node("strong", value));
    if (sub) box.append(node("small", sub));
    return box;
  }

  async function load() {
    host.replaceChildren(node("p", "Checking backend reliability status…", "state-box"));
    try {
      const [overview, rel, db, auto] = await Promise.all([
        api("market/overview").catch(() => null),
        api("reliability/status").catch(() => null),
        api("monitor/database").catch(() => null),
        api("monitor/automation").catch(() => null),
      ]);
      host.replaceChildren();
      const status =
        auto?.status === "stale"
          ? "STALE"
          : rel?.data_status || db?.data_status || "UNAVAILABLE";
      setBadge(badge, status);

      const grid = node("div", "", "kpi-grid");
      grid.append(
        kpi(
          "Market overview",
          overview ? overview.security_count + " securities" : "Unavailable",
          overview
            ? overview.listing_count + " listings · " + (overview.issue_count ?? 0) + " issues"
            : "No response",
        ),
        kpi(
          "Reliability",
          rel?.status || "Unavailable",
          rel?.clock || "",
        ),
        kpi(
          "Database",
          db?.database || "Unavailable",
          "Migrations: " + (db?.migrations || "—"),
        ),
        kpi(
          "Automation worker",
          auto?.status || "Unavailable",
          "Delivery enabled: " + String(Boolean(auto?.delivery_enabled)),
        ),
      );
      host.append(grid);

      if (auto?.status === "stale") {
        host.append(
          node(
            "p",
            "Automation worker last run is older than the 3-minute freshness window (STALE).",
            "state-box stale",
          ),
        );
      }

      const details = document.createElement("details");
      details.append(
        node("summary", "n8n workflow previews (6 inactive · external messaging disabled)"),
      );
      const wfGrid = node("div", "", "workflow-grid");
      for (const [slug, title, mode] of workflows) {
        const item = node("div", "", "workflow-item");
        const state = node("span", "INACTIVE", "badge plain");
        state.dataset.status = "UNAVAILABLE";
        const top = node("div", "", "heading");
        top.append(node("strong", title), state);
        item.append(top, node("small", "/v1/hooks/" + slug), node("small", mode));
        wfGrid.append(item);
      }
      details.append(wfGrid);
      host.append(details);

      const p3 = document.createElement("details");
      p3.append(
        node("summary", "Phase 3 workflow blueprints (6 inactive · spend limit ₹0)"),
      );
      const p3Grid = node("div", "", "workflow-grid");
      for (const [slug, title, mode] of [
        ["scheduled-eod-import", "Authorized EOD import", "18:30 IST · Mon–Fri (inactive)"],
        ["research-indicators-refresh", "Indicators & sector research", "19:00 IST · Mon–Fri (inactive)"],
        ["drift-retrain-request", "Drift & retrain request", "19:30 IST · Mon–Fri (inactive)"],
        ["mutual-fund-nav-update", "Mutual fund NAV validation", "21:00 IST · Mon–Fri (inactive)"],
        ["weekly-research-report", "Weekly research summary", "10:00 IST · Sat (inactive)"],
        ["monthly-financial-summary", "Monthly financial summary", "10:00 IST · 1st (inactive)"],
      ]) {
        const item = node("div", "", "workflow-item");
        const state = node("span", "BLUEPRINT", "badge plain");
        state.dataset.status = "UNAVAILABLE";
        const top = node("div", "", "heading");
        top.append(node("strong", title), state);
        item.append(top, node("small", slug + ".json"), node("small", mode));
        p3Grid.append(item);
      }
      p3.append(p3Grid);
      host.append(p3);
    } catch {
      setBadge(badge, "ERROR", "Unavailable");
      host.replaceChildren(
        node("p", "System reliability endpoints are unavailable.", "state-box error"),
      );
    }
  }

  load();
  return { reload: load };
}

