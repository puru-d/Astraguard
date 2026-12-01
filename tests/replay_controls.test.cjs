// Run with: node --test tests/replay_controls.test.cjs
// Exercise the shipped UI with a fake clock and API; no browser or API key needed.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8');
const copy=v=>JSON.parse(JSON.stringify(v));
async function setup({end=3000}={}){
 const elements=new Map([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],{value:'',hidden:false,disabled:false,textContent:'',innerHTML:'',style:{},clientWidth:0,options:[],classList:{toggle(){}}}]));
 for(const[id,value]of Object.entries({scenario:'open_circuit',source:'TSURU_2021-04-20',seed:'42',mode:'rules'}))elements.get(id).value=value;
 const timers=new Map(),listeners={},calls=[];let sequence=0,record,delayed=false,release,fail=false;
 const context=vm.createContext({console,performance:{now:()=>0},devicePixelRatio:1,
  document:{hidden:false,getElementById(id){assert(elements.has(id),'Unknown DOM ID '+id);return elements.get(id);},querySelectorAll(){return[];},addEventListener(name,fn){listeners[name]=fn;}},
  window:{addEventListener(){},matchMedia(){return{matches:true};}},
  setTimeout(fn){const id=++sequence;timers.set(id,fn);return id;},clearTimeout(id){timers.delete(id);},requestAnimationFrame(){return++sequence;},cancelAnimationFrame(){},
  fetch:async(path,options)=>{const body=options?.body?JSON.parse(options.body):null;calls.push({path,body});let data;
   if(path==='/api/health')data={status:'ok',detector_available:true,corpus_available:true,llm_configured:true};
   else if(path==='/api/recordings')data=[{id:'TSURU_2021-04-20',held_out:true,injection_allowed:true}];
   else if(path==='/api/procedures'||path==='/api/incidents'&&!body)data=[];
   else if(path==='/api/results')data={};
   else if(path==='/api/incidents'&&body){record={id:'one',time_s:body.initial_time_s,end_time_s:end,state_version:1,status:'observing',investigation:null,executions:[],outcome:null,source:{recording:body.source_id,scenario:body.scenario},current:{satellite:'TSURU',sample_period_s:10,illumination:'sunlit',sensor_validity:{battery_voltage_v:true},total_panel_power_mw:100,battery_current_ma:10,battery_voltage_v:4},event:{status:'nominal',anomaly_score:.5,threshold:1,events:[],incidents:[]},telemetry:[]};data=record;}
   else if(path.endsWith('/advance')){assert.equal(body.state_version,record.state_version);if(delayed)await new Promise(resolve=>release=resolve);if(fail)return{ok:false,status:409,json:async()=>({detail:'Stale state version'})};record={...record,time_s:Math.min(end,record.time_s+body.seconds),state_version:record.state_version+1};data=record;}
   else if(path.endsWith('/investigate')){record={...record,status:'awaiting_approval',investigation:{basis:{time_s:record.time_s},plan:{diagnosis:'panel_open_circuit',summary:'Evidence',hypotheses:[],missing_evidence:[],actions:['derate_panel'],target_channel:'mx_voltage_v'},mode:'rules',model:'deterministic',citations:[],validation:{valid:true,violations:[]},trace:[],latency_ms:0,token_usage:{input_tokens:0,output_tokens:0}}};data=record;}
   else throw Error('Unexpected endpoint '+path);
   return{ok:true,json:async()=>copy(data)};
  }});
 vm.runInContext(source,context);await new Promise(setImmediate);
 async function tick(){assert.equal(timers.size,1);const[id,fn]=timers.entries().next().value;timers.delete(id);return fn();}
 return{elements,timers,calls,context,listeners,tick,start:()=>elements.get('create').onclick(),
  state:()=>vm.runInContext('({replayPlaying,pending,time:incident?.time_s})',context),
  delay(){delayed=true;},release(){release();},fail(){fail=true;}};
}

test('start plays automatically; updates send sample interval × replay speed (6× default) and latest state version',async()=>{
 const h=await setup();await h.start();assert.equal(h.state().replayPlaying,true);assert.equal(h.timers.size,1);
 await h.tick();await h.tick();assert.equal(h.state().time,180);
 const updates=h.calls.filter(c=>c.path.endsWith('/advance'));
 assert.deepEqual(updates.map(c=>c.body),[{seconds:60,state_version:1},{seconds:60,state_version:2}]);assert.equal(h.timers.size,1);
});
test('pause during an in-flight update prevents another update and overlapping requests',async()=>{
 const h=await setup();await h.start();h.delay();const request=h.tick();await new Promise(setImmediate);
 assert.equal(h.state().pending,true);assert.equal(h.timers.size,0);assert.equal(h.elements.get('investigate').disabled,true);
 h.elements.get('replay-toggle').onclick();h.release();await request;
 assert.equal(h.state().replayPlaying,false);assert.equal(h.timers.size,0);assert.equal(h.state().time,120);
});
test('telemetry keeps streaming while an investigated plan awaits approval',async()=>{
 const h=await setup();await h.start();await h.elements.get('investigate').onclick();
 assert.equal(h.state().replayPlaying,true);assert.equal(h.timers.size,1);
 assert.equal(h.elements.get('approve').disabled,false);
 // A pending decision slows playback to 1× (one 10 s sample per update) so the operator has time to decide.
 await h.tick();assert.equal(h.state().time,70);assert.equal(h.elements.get('approve').disabled,false);
 assert.equal(h.elements.get('alarm-banner').hidden,false);
});
test('end of recording stops playback',async()=>{
 const h=await setup({end:70});await h.start();await h.tick();
 assert.equal(h.state().time,70);assert.equal(h.state().replayPlaying,false);assert.equal(h.timers.size,0);
 assert.match(h.elements.get('replay-status').textContent,/End of recording/);
});
test('failed update pauses and displays the error instead of repeatedly retrying',async()=>{
 const h=await setup();await h.start();h.fail();await h.tick();
 assert.equal(h.state().replayPlaying,false);assert.equal(h.timers.size,0);assert.equal(h.elements.get('error').textContent,'Stale state version');
});
test('hiding the tab pauses without an automatic catch-up on return',async()=>{
 const h=await setup();await h.start();h.context.document.hidden=true;h.listeners.visibilitychange();
 assert.equal(h.state().replayPlaying,false);assert.equal(h.timers.size,0);
 h.context.document.hidden=false;h.listeners.visibilitychange();assert.equal(h.timers.size,0);
 h.elements.get('replay-toggle').onclick();assert.equal(h.timers.size,1);
});
