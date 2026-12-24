import { explainReason, label, query, setBadge } from "./model.js";

function node(tag, text = "", cls = "") {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  return n;
}

export function renderDisclosures(container, api, isin, exchange, activeRef) {
  container.replaceChildren();
  const kinds = [
    ["news", "News"],
    ["action", "Corporate Actions"],
    ["fundamentals", "Fundamentals"],
  ];
  for (const [kind, heading] of kinds) {
    const part = node("div");
    const head = node("div", "", "heading");
    head.style.marginTop = "12px";
    head.append(node("h3", heading));
    const badge = node("span", "Loading", "badge");
    badge.dataset.status = "DEMO";
    head.append(badge);
    part.append(head);
    const meta = node("p", "Fetching verified disclosures…", "caption");
    const list = node("div", "", "event-list");
    part.append(meta, list);
    container.append(part);

    api("desk/" + encodeURIComponent(isin) + "/disclosures?" + query({ exchange, kind }))
      .then((d) => {
        if (!activeRef()) return;
        const stale = d.reason === "stale_disclosure";
        setBadge(
          badge,
          stale ? "STALE" : d.data_status || "UNAVAILABLE",
          stale ? "STALE" : d.data_status || "UNAVAILABLE",
        );
        meta.textContent = label(d);
        if (stale) {
          list.append(
            node(
              "p",
              explainReason("stale_disclosure", "english"),
              "state-box stale",
            ),
          );
        }
        if (!Array.isArray(d.items) || !d.items.length) {
          list.append(
            node("p", "No verified " + heading.toLowerCase() + " records available.", "state-box"),
          );
          return;
        }
        for (const x of d.items.slice(0, 6)) {
          const card = node("article", "", "event-card");
          const evMeta = node("div", "", "event-meta");
          evMeta.append(
            node("span", x.source || exchange + " issuer disclosures"),
            node("span", "Published: " + (x.source_timestamp || "—")),
          );
          if (x.received_timestamp)
            evMeta.append(node("span", "Received: " + x.received_timestamp));
          const text =
            x.headline ||
            x.summary ||
            [
              x.period_end,
              x.period,
              x.basis,
              x.revenue_inr != null ? "Revenue ₹" + x.revenue_inr : null,
              x.net_income_inr != null ? "Net income ₹" + x.net_income_inr : null,
              x.net_margin_percent != null
                ? "Margin " + x.net_margin_percent + "%"
                : null,
              "EPS " + (x.eps_inr ?? "—"),
            ]
              .filter(Boolean)
              .join(" · ");
          card.append(evMeta, node("p", text || "Record details unavailable."));
          list.append(card);
        }
      })
      .catch(() => {
        if (!activeRef()) return;
        setBadge(badge, "ERROR", "Unavailable");
        meta.textContent = "UNAVAILABLE · Could not load " + heading.toLowerCase() + ".";
        list.append(
          node(
            "p",
            "Disclosures unavailable or private archive is not configured.",
            "state-box error",
          ),
        );
      });
  }
}

