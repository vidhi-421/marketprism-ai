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
export function plotChart(container, readout) {
  let data = [],
    length = 60,
    line = false;
  function render() {
    const bars = data.slice(-length);
    container.replaceChildren();
    readout.replaceChildren();
    if (!bars.length) {
      container.textContent = "No verified price history available.";
      return;
    }
    const width = Math.max(container.clientWidth, 230),
      w = width - 64,
      h = 182,
      step = w / bars.length,
      maxVol = Math.max(...bars.map((b) => b.volume)),
      low = Math.min(...bars.map((b) => b.low)),
      high = Math.max(...bars.map((b) => b.high));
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
    root.addEventListener("pointermove", (e) =>
      inspect(
        Math.floor((e.clientX - root.getBoundingClientRect().left) / step),
      ),
    );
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
  };
}
