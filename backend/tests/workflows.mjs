import {readFileSync, readdirSync} from "node:fs";
import assert from "node:assert/strict";
import {runInNewContext} from "node:vm";

const files = readdirSync("n8n").filter(name => name.endsWith(".json"));
assert.equal(files.length, 6);
for (const file of files) {
  const workflow = JSON.parse(readFileSync("n8n/" + file, "utf8"));
  const script = workflow.nodes.find(n => n.name === "Preview").parameters.jsCode;
  const json = {event_id:"sample", source_timestamp:"2026-03-31T10:00:00Z"};
  const input = {$input:{first:()=>({json})}};
  const [item] = runInNewContext("(() => {" + script + "})()", input, {timeout:500});
  assert.equal(item.json.data_status,"DEMO");
  assert.equal(item.json.sent,false);
  assert.equal(item.json.delivery_enabled,false);
  assert.equal(item.json.backend_path,"/v1/hooks/" + file.slice(0,-5));
  assert.equal(item.json.idempotency_key,item.json.event+"/sample");
  console.log(file,"OK");
}
