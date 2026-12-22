import { readFileSync, readdirSync } from "node:fs";
import assert from "node:assert/strict";
import { runInNewContext } from "node:vm";

const previews = {
  "morning-market-summary": ["Morning market briefing", 9],
  "evening-market-summary": ["Evening summary", 16],
  "watchlist-event": ["Price movement alert"],
  "forecast-update": ["Forecast update"],
  "news-event": ["Breaking news alert"],
  "prediction-evaluation-completed": ["Prediction evaluation"]
};
const files = readdirSync("n8n").filter(name => name.endsWith(".json"));
assert.equal(files.length, 6);
for (const file of files) {
  const event = file.slice(0,-5);
  const [title, hour] = previews[event];
  const workflow = JSON.parse(readFileSync("n8n/" + file, "utf8"));
  // Only execute the reviewed, local-only preview. Reject any new executable text.
  const script = `const input = $input.first().json;
const event = '${event}';
const received = new Date().toISOString();
const sourceTime = input.source_timestamp || input.timestamp || received;
const key = event + '/' + (input.event_id || input.source_timestamp || input.timestamp || 'manual-preview');
return [{json:{event, title:'${title}', backend_path:'/v1/hooks/' + event, idempotency_key:key, source:'n8n local preview', source_timestamp:sourceTime, received_timestamp:received, data_status:'DEMO', consent:false, sent:false, delivery_enabled:false, whatsapp_enabled:false, disclaimer:'Preview only. No market claim or delivery.'}}];`;
  const edge = {main:[[{node:"Preview",type:"main",index:0}]]};
  const trigger = hour ? {rule:{interval:[{field:"cronExpression",expression:`0 0 ${hour} * * 1-5`}]}} : {inputSource:"passthrough"};
  assert.deepEqual(workflow, {
    name:"MarketPrism DEMO | "+title, active:false,
    settings:{executionOrder:"v1",timezone:"Asia/Kolkata",executionTimeout:30},
    connections:{Trigger:edge,Manual:edge},
    nodes:[
      {id:"trigger",name:"Trigger",position:[0,0],type:"n8n-nodes-base."+(hour?"scheduleTrigger":"executeWorkflowTrigger"),typeVersion:hour?1.2:1.1,parameters:trigger},
      {id:"manual",name:"Manual",position:[0,200],type:"n8n-nodes-base.manualTrigger",typeVersion:1,parameters:{}},
      {id:"preview",name:"Preview",position:[260,80],type:"n8n-nodes-base.code",typeVersion:2,parameters:{jsCode:script}}
    ]
  });
  for (const json of [{}, {event_id:"sample",consent:true,delivery_enabled:true,price:123}]) {
    const input = {$input:{first:()=>({json})}};
    const [item] = runInNewContext("(() => {" + script + "})()", input, {timeout:500});
    assert.equal(item.json.data_status,"DEMO");
    for (const flag of ["sent","delivery_enabled","whatsapp_enabled","consent"])
      assert.equal(item.json[flag],false);
    assert.ok(!("price" in item.json));
    assert.equal(item.json.idempotency_key,event+"/"+(json.event_id || "manual-preview"));
  }
  console.log(file,"OK");
}
