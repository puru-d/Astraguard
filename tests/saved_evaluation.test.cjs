const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/saved-evaluation.js','utf8'),html=fs.readFileSync('web/index.html','utf8');
async function setup(){
 const elements=new Map([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],{value:'',hidden:true,disabled:false,textContent:'',innerHTML:'',attrs:{},setAttribute(k,v){this.attrs[k]=v;},getAttribute(k){return this.attrs[k]??null;}}]));
 const listeners={},calls=[];let release;
 const summary={unique_cases:385,planned_mode_trials:1155,total_actual_attempts:1589,retry_attempted:434,first_pass_summary:{errors:434},limitations:['Pending <script>review</script>'],modes:Object.fromEntries(['rules','rag','deepagents'].map(mode=>[mode,{attempted:385,passed:mode==='rules'?337:mode==='rag'?263:127,failed:0,errors:0}]))};
 const cases=[{case_id:'EPS-GOLD-00001',scenario:'open_circuit',source_id:'TSURU'},{case_id:'EPS-GOLD-00002',scenario:'control',source_id:'TSURU'}];
 const document={getElementById(id){assert(elements.has(id),'Unknown DOM ID '+id);return elements.get(id);},addEventListener(type,fn){listeners[type]=fn;},dispatchEvent(event){return listeners[event.type]?.(event);}};
 const context=vm.createContext({document,console,fetch:async(path,options)=>{
  assert.equal(options,undefined,'Saved evaluation must only issue GETs');calls.push(path);
  assert(path.startsWith('/api/evaluation/'),'No operational API calls');
  let data;if(path.endsWith('/summary'))data=summary;else if(path.endsWith('/cases'))data=cases;
  else if(path.endsWith('EPS-GOLD-00001')){if(release===true)await new Promise(resolve=>release=resolve);data={case_id:'EPS-GOLD-00001',expected:{diagnoses:['panel_open_circuit']}};}
  else data={case_id:'EPS-GOLD-00002',expected:{diagnoses:['normal']}};
  return{ok:true,json:async()=>data};
 }});
 vm.runInContext(source,context);
 const change=view=>document.dispatchEvent({type:'astraguard:viewchange',detail:view});
 async function flush(){for(let i=0;i<4;i++)await new Promise(setImmediate);}
 return{elements,context,document,calls,change,flush,delay(){release=true;},release(){release();}};
}
test('operational startup makes no saved-report request; the tab loads only read-only data once',async()=>{
 const h=await setup();assert.equal(h.calls.length,0);
 h.change('operations');await h.flush();assert.equal(h.calls.length,0);
 h.change('saved-evaluation');await h.flush();assert.equal(h.calls.length,3);
 assert.match(h.elements.get('saved-evaluation-summary').innerHTML,/337/);
 assert.match(h.elements.get('saved-evaluation-limitations').innerHTML,/&lt;script&gt;/);
 assert.doesNotMatch(h.elements.get('saved-evaluation-limitations').innerHTML,/<script>/);
 h.change('saved-evaluation');await h.flush();assert.equal(h.calls.length,3);
 assert.equal(h.elements.get('saved-report-frame').getAttribute('src'),null);
});
test('the embedded report is opt-in and does not execute a benchmark',async()=>{
 const h=await setup();const button=h.elements.get('saved-report-toggle'),frame=h.elements.get('saved-report-frame');
 button.onclick();assert.equal(frame.hidden,false);assert.equal(frame.getAttribute('src'),'/api/evaluation/report');
 button.onclick();assert.equal(frame.hidden,true);assert.equal(h.calls.length,0);
});
test('a slow case response cannot replace a newer selected reference',async()=>{
 const h=await setup();h.change('saved-evaluation');await h.flush();
 h.delay();h.elements.get('saved-case-select').value='EPS-GOLD-00001';const old=h.elements.get('saved-case-select').onchange();
 h.elements.get('saved-case-select').value='EPS-GOLD-00002';await h.elements.get('saved-case-select').onchange();
 h.release();await old;
 assert.match(h.elements.get('saved-case-detail').textContent,/EPS-GOLD-00002/);
});
test('the shipped navigation pauses replay when opening the saved evaluation tab',async()=>{
 const h=await setup(),pauses=[];
 const button={dataset:{view:'saved-evaluation'},classList:{toggle(){}}};
 const views=[{id:'operations',hidden:false},{id:'saved-evaluation',hidden:true}];
 h.document.querySelectorAll=selector=>selector==='.view'?views:[button];
 h.context.setReplay=(...args)=>pauses.push(args);h.context.draw=()=>{};
 h.context.$=id=>h.elements.get(id);h.context.CustomEvent=class{constructor(type,options){this.type=type;this.detail=options.detail;}};
 const navigation=fs.readFileSync('web/app.js','utf8').match(/^document\.querySelectorAll\('\[data-view\]'\).+$/m)[0];
 vm.runInContext(navigation,h.context);button.onclick();await h.flush();
 assert.deepEqual(pauses,[[false,'Paused while viewing another page']]);
 assert.equal(views[0].hidden,true);assert.equal(views[1].hidden,false);
 assert.equal(h.calls.length,3);
});
