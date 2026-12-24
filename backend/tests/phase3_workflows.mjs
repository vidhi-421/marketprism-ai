import { readFileSync, readdirSync } from "node:fs";
import assert from "node:assert/strict";

const dir = "n8n/phase3-specs";
const files = readdirSync(dir).filter((name) => name.endsWith(".json")).sort();
assert.equal(files.length, 6);
for (const file of files) {
  const wf = JSON.parse(readFileSync(`${dir}/${file}`, "utf8"));
  assert.equal(wf.active, false, file);
  assert.equal(wf.settings.timezone, "Asia/Kolkata", file);
  assert.equal(wf.settings.executionTimeout, 60, file);
  assert.ok(Array.isArray(wf.nodes) && wf.nodes.length >= 2, file);
  for (const node of wf.nodes) {
    assert.ok(!("credentials" in node), `${file} must not embed credentials`);
  }
  const serialized = JSON.stringify(wf);
  assert.ok(!/https?:\/\//i.test(serialized), `${file} must not hardcode URLs`);
  assert.ok(serialized.includes('"delivery_enabled":false') || serialized.includes("delivery_enabled:false"), file);
  console.log(file, "OK");
}
