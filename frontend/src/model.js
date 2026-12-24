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
    data.source,
    data.source_timestamp && "As of " + data.source_timestamp,
    data.received_timestamp && "Received " + data.received_timestamp,
    data.abstained && (data.reason || "Abstained"),
  ]
    .filter(Boolean)
    .join(" · ");
export const pct = (n) =>
  Number.isFinite(n) ? (100 * n).toFixed(1) + "%" : "—";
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
