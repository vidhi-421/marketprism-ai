import { readFileSync, readdirSync } from "node:fs";
import assert from "node:assert/strict";

import { runInNewContext } from "node:vm";

const hooks = {
  "drift-retrain-request":"forecast-update",
  "monthly-financial-summary":"morning-market-summary",
  "mutual-fund-nav-update":"prediction-evaluation-completed",
  "research-indicators-refresh":"evening-market-summary",
  "scheduled-eod-import":"morning-market-summary",
  "weekly-research-report":"evening-market-summary",
};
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
  assert.deepEqual(wf.nodes.map(n=>n.type), ["n8n-nodes-base.scheduleTrigger","n8n-nodes-base.code"]);
  const job = file.slice(0,-5);
  assert.ok(Object.hasOwn(hooks,job));
  const expected = `const now = new Date().toISOString(); return [{json:{job:'${job}',backend_hook:'/v1/hooks/${hooks[job]}',idempotency_key:'${job}/'+now.slice(0,10),data_status:'DEMO',consent:false,sent:false,delivery_enabled:false,whatsapp_enabled:false,spend_limit_inr:0,retry_max:3,disclaimer:'Inactive blueprint. No live execution.'}}];`;
  assert.deepEqual(wf.nodes[1].parameters, {jsCode: expected});
  const [{json}] = runInNewContext("(() => {" + expected + "})()", {}, {timeout:500});
  assert.equal(json.data_status,"DEMO");
  assert.ok(json.idempotency_key.startsWith(job + "/"));
  for (const flag of ["consent","sent","delivery_enabled","whatsapp_enabled"])
    assert.equal(json[flag],false);
  console.log(file, "OK");
}
