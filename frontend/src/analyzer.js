const pct = n => (n * 100).toFixed(2) + "%";
function line(parent, text, tag = "p") {
  const el = document.createElement(tag);
  el.textContent = text;
  parent.append(el);
  return el;
}

export function allocation(rows) {
  const total = rows.reduce((sum, x) => sum + x.amount, 0);
  if (!Number.isFinite(total) || total <= 0 || rows.some(x => !Number.isFinite(x.amount) || x.amount < 0)) return null;
  const companies = new Map(), sectors = new Map();
  for (const row of rows.filter(x => x.amount > 0)) {
    for (const [map, key] of [[companies, row.isin], [sectors, row.sector || "Unclassified"]])
      map.set(key, (map.get(key) || 0) + row.amount / total);
  }
  return { companies, sectors, hhi: [...companies.values()].reduce((s,w) => s + w*w, 0) };
}

export function portfolio(host, entries) {
  host.replaceChildren();
  const inputs = [];
  const output = document.createElement("div");
  function update() {
    output.replaceChildren();
    const result = allocation(inputs.map(({item,input}) => ({...item, amount: input.value === "" ? 0 : input.valueAsNumber})));
    if (!result) return line(output, "Enter positive amounts in rupees.");
    for (const [isin, w] of result.companies)
      line(output, entries.find(x => x.isin === isin).name + " · " + pct(w));
    for (const [sector, w] of result.sectors)
      line(output, sector + " · " + pct(w) + (w > 0.5 && sector !== "Unclassified" ? " · Majority sector exposure" : ""));
    line(output, "Company concentration (HHI) " + result.hhi.toFixed(3) + " · 1 means a single company.");
  }
  for (const item of new Map(entries.map(x => [x.isin,x])).values()) {
    const label = line(host, item.name, "label");
    const input = document.createElement("input");
    input.type = "number";
    input.min = "0";
    input.step = "0.01";
    input.placeholder = "₹ amount";
    input.oninput = update;
    label.append(input);
    inputs.push({item,input});
  }
  output.setAttribute("aria-live","polite");
  host.append(output);
  update();
}

export function alerts(data, threshold) {
  if (data.data_status !== "HISTORICAL" || !data.selected || !(threshold > 0)) return [];
  const flags = [];
  if (data.selected.volume_ratio >= threshold) flags.push("Volume threshold reached");
  if (data.notices.some(x => x.kind === "news")) flags.push("News filing on the selected session");
  return flags;
}

export function renderAnalyzer(host, api, prefix, exchange, active) {
  host.replaceChildren();
  const load = document.createElement("button");
  load.textContent = "Check market breadth and stock move";
  const body = document.createElement("div");
  const chain = document.createElement("div");
  const options = document.createElement("button");
  options.textContent = "Inspect option chain";
  host.append(load,body,options,chain);
  load.onclick = async () => {
    load.disabled = true;
    body.textContent = "Matching sessions…";
    try {
      const d = await api(prefix + "pulse?exchange=" + exchange);
      if (!active()) return;
      body.replaceChildren();
      line(body,[d.data_status, d.source, d.source_timestamp, d.reason].filter(Boolean).join(" · "));
      if (!d.summary) return;
      const s = d.summary;
      line(body,exchange + " archive breadth · " + s.prior + " to " + s.day,"h3");
      line(body,s.advances + " advances · " + s.declines + " declines · " + s.unchanged + " unchanged · " + s.excluded + " excluded");
      for (const key of ["gainers","losers"])
        line(body,"Top " + key + " · " + (s[key].map(x => x.symbol + " " + pct(x.change)).join(" / ") || "None"));
      line(body,"Why did this stock move?","h3");
      if (d.selected) {
        line(body,d.selected.symbol + " closed " + pct(d.selected.change) + " versus the preceding observed session. Volume was " + d.selected.volume_ratio.toFixed(2) + "× the prior volume.");
        line(body,"Same-day disclosures are context only. A cause cannot be established.");
        if (!d.notices.length) line(body,"No matching disclosures on file.");
        for (const n of d.notices) line(body,n.published + " · " + n.title + " · " + n.reference);
        const label = line(body,"Session alerts · volume multiple ", "label");
        const input = document.createElement("input");
        input.type = "number"; input.value = "2"; input.min = "0.01"; input.step = "0.01";
        label.append(input);
        const flags = line(body,"");
        const check = () => { flags.textContent = input.valueAsNumber > 0 ? alerts(d,input.valueAsNumber).join(" · ") || "No matching session alerts" : "Enter a positive multiple"; };
        input.oninput = check;
        check();
      } else line(body,"No comparable pair for this listing.");
      line(body,"Corporate actions and earnings calendar","h3");
      line(body,"Issuer filings · effective date when supplied, otherwise publication date. Earnings dates are filing dates.");
      if (!d.calendar.length) line(body,"No dated filings available.");
      for (const e of d.calendar) line(body,e.day + " · " + e.title + " · " + e.reference);
    } catch { if (active()) body.textContent = "UNAVAILABLE · Check archive access."; }
    finally { load.disabled = false; }
  };
  options.onclick = async () => {
    options.disabled = true;
    chain.textContent = "Checking snapshot…";
    try {
      const d = await api(prefix + "options?exchange=" + exchange);
      if (!active()) return;
      chain.replaceChildren();
      line(chain,[d.data_status,d.source,d.source_timestamp,d.reason].filter(Boolean).join(" · "));
      if (d.abstained || d.data_status !== "HISTORICAL") return;
      line(chain,"Expiry " + d.expiry + " · Call OI " + d.call_oi + " · Put OI " + d.put_oi + " · Snapshot PCR " + (d.pcr?.toFixed(3) ?? "Unavailable"));
      for (const leg of d.contracts) line(chain,leg.side + " " + leg.strike + " · " +
        ["oi","iv","delta","gamma","theta","vega","rho"].map(k => k.toUpperCase() + " " + (leg[k] ?? "—")).join(" · "));
    } catch { if (active()) chain.textContent = "UNAVAILABLE · No verified option snapshot."; }
    finally { options.disabled = false; }
  };
}
