import { cp, mkdir } from "node:fs/promises";
await mkdir("dist", { recursive: true });
for (const file of [
  "index.html",
  "styles.css",
  "app.js",
  "model.js",
  "risk.js",
  "planning.js",
  "planning.css",
]) {
  await cp("src/" + file, "dist/" + file);
}
