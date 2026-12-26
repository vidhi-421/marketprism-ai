import { rupees } from "./risk.js";
export function change(bars) {
  if (bars.length < 2) return null;
  const before = bars.at(-2).close;
  return before > 0 ? (bars.at(-1).close / before - 1) * 100 : null;
}
export function percent(n) {
  return Number.isFinite(n) ? (n > 0 ? "+" : "") + n.toFixed(2) + "%" : "—";
}
export function color(n) {
  return n > 0 ? "gain" : n < 0 ? "loss" : "flat";
}
export function windowSummary(bars) {
  if (!bars.length) return null;
  const first = bars[0].close;
  const last = bars.at(-1).close;
  const high = Math.max(...bars.map((b) => b.high));
  const low = Math.min(...bars.map((b) => b.low));
  const avgVolume =
    bars.reduce((sum, b) => sum + b.volume, 0) / bars.length;
  return {
    sessions: bars.length,
    returnPct: bars.length >= 2 && first > 0 ? (last / first - 1) * 100 : null,
    high,
    low,
    avgVolume,
  };
}
export function sma(bars, period = 20) {
  return bars.map((_, i) => {
    if (i + 1 < period) return null;
    let sum = 0;
    for (let j = i + 1 - period; j <= i; j++) sum += bars[j].close;
    return sum / period;
  });
}
export function ema(bars, period = 20) {
  const out = [];
  const k = 2 / (period + 1);
  /** @type {number|null} */
  let prev = null;
  for (let i = 0; i < bars.length; i++) {
    if (i + 1 < period) {
      out.push(null);
    } else if (prev === null) {
      let sum = 0;
      for (let j = 0; j < period; j++) sum += bars[j].close;
      prev = sum / period;
      out.push(prev);
    } else {
      prev = bars[i].close * k + prev * (1 - k);
      out.push(prev);
    }
  }
  return out;
}
export function bollinger(bars, period = 20, mult = 2) {
  const mid = sma(bars, period);
  const upper = [];
  const lower = [];
  for (let i = 0; i < bars.length; i++) {
    if (mid[i] === null) {
      upper.push(null);
      lower.push(null);
      continue;
    }
    let variance = 0;
    for (let j = i + 1 - period; j <= i; j++) {
      const diff = bars[j].close - mid[i];
      variance += diff * diff;
    }
    const sd = Math.sqrt(variance / period);
    upper.push(mid[i] + mult * sd);
    lower.push(mid[i] - mult * sd);
  }
  return { upper, lower };
}
export function rollingVwap(bars, period = 20) {
  return bars.map((_, i) => {
    const start = Math.max(0, i + 1 - period);
    let pv = 0;
    let vol = 0;
    for (let j = start; j <= i; j++) {
      const b = bars[j];
      const typical = (b.high + b.low + b.close) / 3;
      pv += typical * b.volume;
      vol += b.volume;
    }
    return vol > 0 ? pv / vol : null;
  });
}
export function normalizedSeries(bars) {
  if (!bars.length || !(bars[0].close > 0)) return [];
  const base = bars[0].close;
  return bars.map((b) => ({
    timestamp: b.timestamp,
    value: (b.close / base - 1) * 100,
  }));
}
export function verifiedBars(data) {
  if (
    data.abstained ||
    !Array.isArray(data.candles) ||
    !["DEMO", "DELAYED", "HISTORICAL", "LIVE", "NSE_DELAYED"].includes(
      data.data_status,
    )
  )
    return [];
  return data.candles.every(
    (b, i) =>
      [b.open, b.close, b.high, b.low].every(
        (v) => Number.isFinite(v) && v > 0,
      ) &&
      b.low <= Math.min(b.open, b.close) &&
      b.high >= Math.max(b.open, b.close) &&
      Number.isFinite(b.volume) &&
      b.volume >= 0 &&
      Number.isFinite(Date.parse(b.timestamp)) &&
      (!i ||
        Date.parse(data.candles[i - 1].timestamp) < Date.parse(b.timestamp)),
  )
    ? data.candles
    : [];
}
export function svg(tag, fields) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(fields))
    element.setAttribute(key, String(value));
  return element;
}
const date = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  timeZone: "Asia/Kolkata",
});
function overlayPoints(values, x, y) {
  const segments = [];
  let current = [];
  values.forEach((v, i) => {
    if (Number.isFinite(v)) {
      current.push(x(i) + "," + y(v));
    } else if (current.length) {
      segments.push(current.join(" "));
      current = [];
    }
  });
  if (current.length) segments.push(current.join(" "));
  return segments;
}
export function plotComparison(container, entryA, entryB) {
  container.replaceChildren();
  const sA = normalizedSeries(entryA.bars);
  const sB = normalizedSeries(entryB.bars);
  if (sA.length < 2 || sB.length < 2) {
    const empty = document.createElement("p");
    empty.className = "state-box";
    empty.textContent =
      "Normalized performance chart needs at least 2 verified sessions for both listings.";
    container.append(empty);
    return;
  }
  const legend = document.createElement("div");
  legend.className = "compare-legend";
  for (const [label, cls, series] of [
    [entryA.label, "", sA],
    [entryB.label, "alt", sB],
  ]) {
    const item = document.createElement("span");
    const swatch = document.createElement("i");
    if (cls) swatch.className = cls;
    item.append(swatch, label + " (" + percent(series.at(-1).value) + ")");
    legend.append(item);
  }
  container.append(legend);
  const allVals = [...sA, ...sB].map((p) => p.value).concat(0);
  const low = Math.min(...allVals);
  const high = Math.max(...allVals);
  const span = high - low || 1;
  const width = Math.max(container.clientWidth || 460, 240);
  const w = width - 58;
  const h = 152;
  const y = (v) => 10 + ((high - v) / span) * (h - 20);
  const maxLen = Math.max(sA.length, sB.length);
  const x = (i, len) =>
    len <= 1 ? w / 2 : (i / (len - 1)) * w;
  const root = svg("svg", {
    viewBox: "0 0 " + width + " 182",
    role: "img",
    "aria-label":
      "Normalized percentage performance comparison for " +
      entryA.label +
      " and " +
      entryB.label,
  });
  for (let i = 0; i <= 3; i++) {
    const v = high - (span * i) / 3;
    const ln = svg("line", { x1: 0, x2: w, y1: y(v), y2: y(v), class: "gridline" });
    const txt = svg("text", { x: w + 6, y: y(v) + 4 });
    txt.textContent = percent(v);
    root.append(ln, txt);
  }
  const pA = svg("polyline", {
    points: sA.map((p, i) => x(i, sA.length) + "," + y(p.value)).join(" "),
    class: "series",
  });
  const pB = svg("polyline", {
    points: sB.map((p, i) => x(i, sB.length) + "," + y(p.value)).join(" "),
    class: "series-alt",
  });
  root.append(pA, pB);
  const startLabel = svg("text", { x: 2, y: 174 });
  startLabel.textContent = "Session 1";
  const endLabel = svg("text", { x: w, y: 174, "text-anchor": "end" });
  endLabel.textContent = "Session " + maxLen;
  root.append(startLabel, endLabel);
  container.append(root);
  if (
    sA[0].timestamp.slice(0, 10) !== sB[0].timestamp.slice(0, 10) ||
    sA.at(-1).timestamp.slice(0, 10) !== sB.at(-1).timestamp.slice(0, 10)
  ) {
    const note = document.createElement("small");
    note.textContent =
      "Windows have different session dates. Each line shows % change from its own first loaded bar.";
    container.append(note);
  }
}
export function plotChart(container, readout) {
  let data = [],
    length = 60,
    line = false,
    activeOverlays = new Set();
  function render() {
    const bars = data.slice(-length);
    container.replaceChildren();
    readout.replaceChildren();
    if (!bars.length) {
      const box = document.createElement("p");
      box.className = "state-box";
      box.textContent = "No verified price history available.";
      container.append(box);
      return;
    }
    const offsetStart = data.length - bars.length;
    const width = Math.max(container.clientWidth, 230),
      w = width - 66,
      h = 182,
      step = w / bars.length,
      maxVol = Math.max(...bars.map((b) => b.volume));
    const overlaySeries = {};
    if (activeOverlays.has("sma20"))
      overlaySeries.sma20 = sma(data, 20).slice(offsetStart);
    if (activeOverlays.has("ema20"))
      overlaySeries.ema20 = ema(data, 20).slice(offsetStart);
    if (activeOverlays.has("vwap"))
      overlaySeries.vwap = rollingVwap(data, 20).slice(offsetStart);
    if (activeOverlays.has("bb")) {
      const bands = bollinger(data, 20, 2);
      overlaySeries.bbUpper = bands.upper.slice(offsetStart);
      overlaySeries.bbLower = bands.lower.slice(offsetStart);
    }
    const priceValues = bars.flatMap((b) => [b.low, b.high]);
    for (const arr of Object.values(overlaySeries)) {
      for (const v of arr) if (Number.isFinite(v)) priceValues.push(v);
    }
    const low = Math.min(...priceValues),
      high = Math.max(...priceValues);
    const y = (v) =>
      high === low ? h / 2 : 9 + ((high - v) / (high - low)) * (h - 18);
    const x = (i) => (i + 0.5) * step;
    const root = svg("svg", {
      viewBox: "0 0 " + width + " 255",
      role: "img",
      tabindex: 0,
      "aria-label":
        (line ? "Closing prices" : "Daily candles") +
        " and volume for " +
        bars.length +
        " sessions. Use left and right arrows to inspect.",
    });
    container.append(root);
    function draw(tag, attrs, text = "") {
      const item = svg(tag, attrs);
      item.textContent = text;
      root.append(item);
      return item;
    }
    for (let i = 0; i <= 4; i++) {
      const v = high - ((high - low) * i) / 4;
      if (i && high === low) break;
      draw("line", { x1: 0, x2: w, y1: y(v), y2: y(v), class: "gridline" });
      draw(
        "text",
        { x: w + 6, y: y(v) + 4 },
        v.toLocaleString("en-IN", { maximumFractionDigits: 2 }),
      );
    }
    const body = Math.min(22, step * 0.66);
    const every = Math.max(
      1,
      Math.ceil(bars.length / Math.max(2, Math.floor(w / 75))),
    );
    bars.forEach((b, i) => {
      const c = color(b.close - b.open),
        cx = x(i);
      if (!line) {
        draw("line", {
          x1: cx,
          x2: cx,
          y1: y(b.high),
          y2: y(b.low),
          class: "wick " + c,
        });
        draw("rect", {
          x: cx - body / 2,
          y: y(Math.max(b.open, b.close)),
          width: body,
          height: Math.max(1, Math.abs(y(b.open) - y(b.close))),
          class: c,
        });
      }
      if (maxVol) {
        const height = (b.volume / maxVol) * 32;
        draw("rect", {
          x: cx - body / 2,
          y: 226 - height,
          width: body,
          height,
          class: c,
          opacity: 0.45,
        });
      }
      if (i % every === 0)
        draw(
          "text",
          { x: Math.max(cx, 21), y: 247, "text-anchor": "middle" },
          date.format(new Date(b.timestamp)),
        );
    });
    if (line) {
      draw("polyline", {
        points: bars.map((b, i) => x(i) + "," + y(b.close)).join(" "),
        class: "series",
      });
      draw("circle", {
        cx: x(bars.length - 1),
        cy: y(bars.at(-1).close),
        r: 4,
        class: "point",
      });
    }
    const classMap = {
      sma20: "overlay-sma",
      ema20: "overlay-ema",
      vwap: "overlay-vwap",
      bbUpper: "overlay-bb",
      bbLower: "overlay-bb",
    };
    for (const [key, series] of Object.entries(overlaySeries)) {
      for (const pts of overlayPoints(series, x, y)) {
        if (pts.includes(" ")) draw("polyline", { points: pts, class: classMap[key] });
      }
    }
    const marker = draw("line", { y1: 0, y2: 228, class: "marker" });
    let position;
    function inspect(i) {
      position = Math.max(0, Math.min(i, bars.length - 1));
      const b = bars[position];
      marker.setAttribute("x1", String(x(position)));
      marker.setAttribute("x2", String(x(position)));
      const summary =
        date.format(new Date(b.timestamp)) +
        " · O " +
        rupees(b.open) +
        "   H " +
        rupees(b.high) +
        "   L " +
        rupees(b.low) +
        "   C " +
        rupees(b.close) +
        "   Vol " +
        b.volume.toLocaleString("en-IN");
      readout.textContent = summary;
      root.setAttribute("aria-description", summary);
    }
    inspect(bars.length - 1);
    root.addEventListener("pointermove", (e) => {
      const rect = root.getBoundingClientRect();
      const scaledX = ((e.clientX - rect.left) / (rect.width || 1)) * width;
      inspect(Math.floor(scaledX / step));
    });
    root.addEventListener("pointerleave", () => inspect(bars.length - 1));
    root.addEventListener("keydown", (e) => {
      if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
        e.preventDefault();
        inspect(position + (e.key === "ArrowLeft" ? -1 : 1));
      }
    });
  }
  new ResizeObserver(render).observe(container);
  return {
    show(bars) {
      data = bars;
      render();
    },
    period(n) {
      length = n;
      render();
    },
    line(on) {
      line = on;
      render();
    },
    toggleOverlay(name) {
      if (activeOverlays.has(name)) activeOverlays.delete(name);
      else activeOverlays.add(name);
      render();
      return activeOverlays.has(name);
    },
  };
}
