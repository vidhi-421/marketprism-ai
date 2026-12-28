import { cp, mkdir } from "node:fs/promises";
await mkdir("dist", { recursive: true });
for (const file of [
  "index.html",
  "styles.css",
  "app.js",
  "fixture-policy.js",
  "analyzer.js",
  "chat.js",
  "theme.js",
  "dashboard.js",
  "navigation.js",
  "chart.js",
  "model.js",
  "risk.js",
  "planning.js",
  "planning.css",
  "watchlist.js",
  "ml.js",
  "events.js",
  "funds.js",
  "system.js",
  "quant.js",
]) {
  await cp("src/" + file, "dist/" + file);
}
await cp("src/fonts", "dist/fonts", { recursive: true });
