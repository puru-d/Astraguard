// Run with: node --test tests/replay_controls.test.cjs
// Exercise the shipped UI with a fake clock and API; no browser or API key needed.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8');
const copy=v=>JSON.parse(JSON.stringify(v));
async function setup({end=3000,reportStatus='awaiting_approval'}={}){
 const elements=new Map([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],{value:'',hidden:false,disabled:false,textContent:'',innerHTML:'',style:{},clientWidth:0,options:[],attrs:{},setAttribute(k,v){this.attrs[k]=v;},getAttribute(k){return this.attrs[k];},classList:{toggle(){}}}]));
 for(const[id,value]of Object.entries({scenario:'open_circuit',source:'TSURU_2021-04-20',seed:'42',mode:'rules','chart-channel':'panels'}))elements.get(id).value=value;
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
   else if(path.endsWith('/advance')){assert.equal(body.state_version,record.state_version);if(delayed)await new Promise(resolve=>release=resolve);if(fail)return{ok:false,status:409,json:async()=>({detail:'Stale state version'})};record={...record,time_s:Math.min(end,record.time_s+body.seconds),state_version:record.state_version+1,status:'observing',investigation:null,human_review:null};data=record;}
   else if(path.endsWith('/investigate')){assert.equal(timers.size,0,'Investigation must cancel automatic playback first');record={...record,status:reportStatus,investigation:{plan_id:'plan-'+calls.length,state_version:record.state_version,plan:{diagnosis:'panel_open_circuit',summary:'Evidence',hypotheses:[],missing_evidence:[],actions:reportStatus==='awaiting_approval'?['derate_panel']:[],target_channel:'mx_voltage_v'},mode:'rules',model:'deterministic',citations:[],validation:{valid:true,violations:[]},trace:[],latency_ms:0,token_usage:{input_tokens:0,output_tokens:0}}};data=record;}
   else if(path.endsWith('/acknowledge')){assert.equal(body.plan_id,record.investigation.plan_id);assert.equal(body.state_version,record.state_version);assert.notEqual(record.status,'awaiting_approval');record={...record,human_review:{...body,at_utc:'2026-12-03T10:00:00Z'}};data=record;}
   else throw Error('Unexpected endpoint '+path);
   return{ok:true,json:async()=>copy(data)};
  }});
 vm.runInContext(source,context);await new Promise(setImmediate);
 async function tick(){assert.equal(timers.size,1);const[id,fn]=timers.entries().next().value;timers.delete(id);return fn();}
 return{elements,timers,calls,context,listeners,tick,start:()=>elements.get('create').onclick(),
  state:()=>vm.runInContext('({replayPlaying,pending,time:incident?.time_s})',context),
  delay(){delayed=true;},release(){release();},fail(){fail=true;}};
}

test('start plays automatically; updates use the source sample interval and latest state version',async()=>{
 const h=await setup();await h.start();assert.equal(h.state().replayPlaying,true);assert.equal(h.timers.size,1);
 await h.tick();await h.tick();assert.equal(h.state().time,1820);
 const updates=h.calls.filter(c=>c.path.endsWith('/advance'));
 assert.deepEqual(updates.map(c=>c.body),[{seconds:10,state_version:1},{seconds:10,state_version:2}]);assert.equal(h.timers.size,1);
});
test('pause during an in-flight update prevents another update and overlapping requests',async()=>{
 const h=await setup();await h.start();h.delay();const request=h.tick();await new Promise(setImmediate);
 assert.equal(h.state().pending,true);assert.equal(h.timers.size,0);assert.equal(h.elements.get('investigate').disabled,true);
 h.elements.get('replay-toggle').onclick();h.release();await request;
 assert.equal(h.state().replayPlaying,false);assert.equal(h.timers.size,0);assert.equal(h.state().time,1810);
});
test('investigation freezes playback and an approval-pending plan cannot resume',async()=>{
 const h=await setup();await h.start();await h.elements.get('investigate').onclick();
 assert.equal(h.state().replayPlaying,false);assert.equal(h.timers.size,0);assert.equal(h.elements.get('replay-toggle').disabled,true);
 h.elements.get('replay-toggle').onclick();assert.equal(h.timers.size,0);assert.equal(h.state().time,1800);
});
test('end of recording stops playback',async()=>{
 const h=await setup({end:1810});await h.start();await h.tick();
 assert.equal(h.state().time,1810);assert.equal(h.state().replayPlaying,false);assert.equal(h.timers.size,0);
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

test('2x and 3x consume larger recorded prefixes while keeping one serialized update timer',async()=>{
 const h=await setup();await h.start();
 h.elements.get('replay-speed-2').onclick();assert.equal(h.timers.size,1);
 assert.equal(h.elements.get('replay-speed-2').getAttribute('aria-pressed'),'true');
 await h.tick();assert.equal(h.state().time,1820);
 h.elements.get('replay-speed-3').onclick();await h.tick();
 assert.equal(h.state().time,1850);
 assert.deepEqual(h.calls.filter(c=>c.path.endsWith('/advance')).map(c=>c.body),[
  {seconds:20,state_version:1},{seconds:30,state_version:2}
 ]);
 assert.equal(h.timers.size,1);
 assert.match(h.elements.get('replay-status').textContent,/3× · 30 recorded seconds/);
 h.elements.get('replay-speed-1').onclick();await h.tick();assert.equal(h.state().time,1860);
});

test('changing speed while paused or awaiting approval cannot advance telemetry',async()=>{
 const h=await setup();await h.start();h.elements.get('replay-toggle').onclick();
 h.elements.get('replay-speed-3').onclick();assert.equal(h.timers.size,0);
 assert.equal(h.state().time,1800);
 await h.elements.get('investigate').onclick();
 h.elements.get('replay-speed-2').onclick();h.elements.get('replay-toggle').onclick();
 assert.equal(h.timers.size,0);assert.equal(h.state().time,1800);
 assert.equal(h.elements.get('approve').disabled,false);
});

test('speed changes during an in-flight update are ignored and a fast replay stops at the end',async()=>{
 const h=await setup({end:1825});await h.start();h.elements.get('replay-speed-3').onclick();
 h.delay();const update=h.tick();await new Promise(setImmediate);
 assert.equal(h.elements.get('replay-speed-1').disabled,true);
 h.elements.get('replay-speed-1').onclick();h.release();await update;
 assert.equal(h.state().time,1825);assert.equal(h.state().replayPlaying,false);
 assert.equal(h.timers.size,0);
 assert.equal(h.calls.find(c=>c.path.endsWith('/advance')).body.seconds,30);
});

test('5x, 10x and 20x retain state-version serialization and approval freezing',async()=>{
 const h=await setup();await h.start();
 for(const speed of [5,10,20]){
  h.elements.get('replay-speed-'+speed).onclick();
  assert.equal(h.timers.size,1);await h.tick();
 }
 assert.equal(h.state().time,2150);
 assert.deepEqual(h.calls.filter(c=>c.path.endsWith('/advance')).map(c=>c.body),[
  {seconds:50,state_version:1},{seconds:100,state_version:2},{seconds:200,state_version:3}
 ]);
 await h.elements.get('investigate').onclick();
 h.elements.get('replay-speed-20').onclick();h.elements.get('replay-toggle').onclick();
 assert.equal(h.timers.size,0);assert.equal(h.state().time,2150);
});

for(const reportStatus of ['monitoring','escalated','blocked'])test(reportStatus+' requires named acknowledgement without action approval',async()=>{
 const h=await setup({reportStatus});await h.start();await h.elements.get('investigate').onclick();
 assert.equal(h.elements.get('report-review-controls').hidden,false);
 assert.equal(h.elements.get('approval-controls').hidden,true);
 assert.equal(h.elements.get('replay-toggle').disabled,true);
 h.elements.get('replay-speed-20').onclick();h.elements.get('replay-toggle').onclick();
 assert.equal(h.timers.size,0);
 await h.elements.get('acknowledge').onclick();
 assert.equal(h.elements.get('error').textContent,'Enter a reviewer name.');
 assert.equal(h.calls.filter(c=>c.path.endsWith('/acknowledge')).length,0);
 h.elements.get('reviewer').value='reviewer';
 const request=h.elements.get('acknowledge').onclick();await h.elements.get('acknowledge').onclick();await request;
 const acknowledgements=h.calls.filter(c=>c.path.endsWith('/acknowledge'));
 assert.equal(acknowledgements.length,1);
 assert.deepEqual(acknowledgements[0].body,{plan_id:acknowledgements[0].body.plan_id,state_version:1,reviewer:'reviewer'});
 assert.equal(h.calls.filter(c=>c.path.endsWith('/decision')).length,0);
 assert.equal(h.elements.get('report-review-controls').hidden,true);
 assert.equal(h.elements.get('review-receipt').hidden,false);
 assert.match(h.elements.get('review-receipt').textContent,/No action authorized or executed/);
 assert.equal(h.state().replayPlaying,false);
 h.elements.get('replay-toggle').onclick();await h.tick();
 assert.equal(h.state().time,2000);assert.equal(h.elements.get('review-receipt').hidden,true);
});

test('recommendation titles, interpretations and retrieved quotes are escaped',async()=>{
 const h=await setup();await h.start();await h.elements.get('investigate').onclick();
 h.context.result={recommendation_sources:[{title:'Unknown <script>title</script>',procedure_id:'EPS-OPS-UNKNOWN',chunk_id:'EPS-OPS-UNKNOWN-C000',text:'Escalate <img src=x>',explanation:'Uncertain <b>cause</b>'}]};
 vm.runInContext('renderRecommendationBasis(result)',h.context);
 const displayed=h.elements.get('recommendation-basis').innerHTML;
 assert.match(displayed,/EPS-OPS-UNKNOWN-C000/);assert.match(displayed,/&lt;script&gt;/);
 assert.match(displayed,/&lt;img src=x&gt;/);assert.match(displayed,/Investigator’s interpretation/);
 assert.doesNotMatch(displayed,/<script>|<img/);
});
