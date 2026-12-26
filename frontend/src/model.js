export function noteText(data, locale = "") {
  const note = data.explanation;
  if (!note) return "";
  const copy =
    locale === "hinglish"
      ? note.hinglish
      : locale === "english"
        ? note.english
        : note.english + " · " + note.hinglish;
  return " · " + note.provider + " · " + copy + " " + note.disclaimer;
}
export const label = (data) =>
  [
    data.data_status || "UNAVAILABLE",
    data.exchange,
    data.model_version,
    data.source,
    data.source_timestamp && "As of " + data.source_timestamp,
    data.received_timestamp && "Received " + data.received_timestamp,
    data.abstained && (data.reason || "Abstained"),
  ]
    .filter(Boolean)
    .join(" · ");
export const pct = (n) =>
  Number.isFinite(n) ? (100 * n).toFixed(1) + "%" : "—";
export const fixedNum = (n, digits = 4) =>
  Number.isFinite(n) ? n.toFixed(digits) : "—";
export function query(values) {
  return new URLSearchParams(
    Object.entries(values).filter(([, v]) => v !== "" && v != null),
  );
}
export function forecastRows(data) {
  return Object.entries(data.forecasts || {}).map(([h, f]) => [
    h,
    f.abstained ? f.reason : f.direction,
    pct(f.confidence),
    pct(f.uncertainty),
    f.walk_forward.correct + " / " + f.walk_forward.evaluated,
    pct(f.walk_forward.accuracy),
  ]);
}
export function trendBadge(trend) {
  if (trend === "up" || trend === "bullish")
    return { key: "bullish", text: "Bullish" };
  if (trend === "down" || trend === "bearish")
    return { key: "bearish", text: "Bearish" };
  if (trend === "sideways" || trend === "neutral")
    return { key: "sideways", text: "Sideways" };
  return null;
}
export function statusKind(status, stale = false) {
  if (stale) return "STALE";
  const value = String(status || "UNAVAILABLE").toUpperCase();
  if (
    ["DEMO", "HISTORICAL", "LIVE", "DELAYED", "NSE_DELAYED", "STALE", "ERROR", "RESEARCH_ONLY", "REAL_DATA_PENDING", "INSUFFICIENT_EVIDENCE"].includes(
      value,
    )
  )
    return value;
  return "UNAVAILABLE";
}
export function displayStatusLabel(status, { stale = false, experimental = false, insufficient = false } = {}) {
  if (experimental) return "EXPERIMENTAL MODEL";
  if (insufficient) return "INSUFFICIENT EVIDENCE";
  const kind = statusKind(status, stale);
  if (kind === "HISTORICAL") return "REAL HISTORICAL DATA";
  if (kind === "DEMO") return "DEMO DATA";
  if (kind === "STALE") return "STALE DATA";
  return kind;
}
const reasonCopy = {
  baseline_not_beaten: [
    "Model did not beat the baseline frequency and persistence checks on validation or holdout.",
    "Model ne validation ya holdout par simple baseline se behtar performance nahi diya.",
  ],
  poor_interval_coverage: [
    "The 90% interval covered fewer than 80% of out-of-sample outcomes.",
    "90% range ne 80% se kam actual outcomes cover kiye, isliye estimate roka gaya.",
  ],
  insufficient_independent_origins: [
    "Fewer than 30 non-overlapping holdout origins are available for this horizon.",
    "Is horizon ke liye 30 se kam alag holdout samples uplabdh hain.",
  ],
  feature_drift: [
    "Recent market features shifted beyond the drift limit (|z| > 3).",
    "Haal ke market features training data se kaafi alag ho gaye hain (drift > 3).",
  ],
  low_confidence: [
    "Calibrated confidence is below the 60% threshold.",
    "Model confidence 60% threshold se kam hai, isliye direction nahi dikhaya gaya.",
  ],
  sparse_walk_forward_fold: [
    "At least one expanding walk-forward fold lacked enough up/down examples.",
    "Walk-forward check ke kisi fold mein up ya down examples kam the.",
  ],
  not_promoted: [
    "Run is complete for research review, but not promoted as an approved release.",
    "Model run tayyar hai, lekin abhi review ke baad approve/promote nahi hua hai.",
  ],
  evaluation_only: [
    "Evaluation-only output. Not enabled for live or directional forecasts.",
    "Yeh sirf evaluation result hai, live forecast ke liye enabled nahi hai.",
  ],
  stale_archive: [
    "Archive data is older than 3 calendar days.",
    "Archive data 3 din se zyada purana (stale) hai.",
  ],
  stale_disclosure: [
    "Latest disclosure is older than the freshness threshold.",
    "Latest disclosure freshness limit se zyada purana (stale) hai.",
  ],
  weak_or_uncertain_signal: [
    "Recent indicators do not agree strongly enough to form a directional signal.",
    "Haal ke indicators ek saaf direction par sehmat nahi hain.",
  ],
  insufficient_matured_examples: [
    "Too few completed historical signals exist to measure confidence.",
    "Confidence naapne ke liye poore hue historical signals kam hain.",
  ],
};
export function explainReason(code, locale = "english") {
  const key = String(code || "").trim();
  const entry = reasonCopy[key];
  if (!entry) return key.replaceAll("_", " ");
  return locale === "hinglish" ? entry[1] : entry[0];
}
export function setBadge(node, status, text = status) {
  if (!node) return;
  const kind = statusKind(status);
  node.textContent = text;
  node.dataset.status = kind;
}
const meanings = {
  Doji: "Open and close nearly coincide.",
  Hammer: "Long lower wick following a decline.",
  "Inverted Hammer": "Long upper wick following a decline.",
  "Shooting Star": "Long upper wick following a rise.",
  "Bullish Engulfing": "A rising body covers the prior falling body.",
  "Bearish Engulfing": "A falling body covers the prior rising body.",
  "Morning Star":
    "A small lower body precedes a recovery past the first midpoint.",
  "Evening Star":
    "A small higher body precedes a decline past the first midpoint.",
  Harami: "An opposite body fits inside the prior body.",
  Marubozu: "The body spans almost the entire daily range.",
  "Pin Bar": "One wick dominates the range.",
  "Inside Bar": "The entire range sits inside the prior range.",
};
export function explain(p) {
  return (
    p.name +
    " · " +
    p.direction +
    " · " +
    pct(p.confidence) +
    " shape confidence. " +
    (meanings[p.name] || "")
  );
}
