const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const A = 'eps_golden_run_'+'a'.repeat(24)+'.json';
const B = 'eps_golden_run_'+'b'.repeat(24)+'.json';
const ids = ['EPS-GOLD-00001','EPS-GOLD-00002','EPS-GOLD-00003','EPS-GOLD-00004'];
const flush = async () => { for(let i=0;i<5;i++) await new Promise(setImmediate); };

async function setup({empty=false, suite=false, resolution=false, caseResponse, runResponse}={}) {
  const html=fs.readFileSync('web/index.html','utf8'), elements=new Map(), calls=[], listeners={};
  const make=()=>({value:'',textContent:'',innerHTML:'',hidden:false,disabled:false,clientWidth:0,options:[],style:{},dataset:{},classList:{toggle(){}},setAttribute(k,v){this[k]=v;},removeAttribute(k){delete this[k];}});
  for(const match of html.matchAll(/id="([^"]+)"/g))elements.set(match[1],make());
  const nav=[...html.matchAll(/<button data-view="([^"]+)" class="nav[^\"]*"/g)].map(m=>({...make(),dataset:{view:m[1]}}));
  const views=[...html.matchAll(/<section id="([^"]+)" class="view"/g)].map(m=>Object.assign(elements.get(m[1]),{id:m[1],hidden:m[1]!=='operations'}));
  const get=id=>{assert(elements.has(id),'Unknown DOM ID '+id);return elements.get(id);};
  for(const[id,value]of Object.entries({scenario:'open_circuit',source:'TSURU_2021-04-20',seed:'42',mode:'rules','chart-channel':'panels'}))get(id).value=value;
  const catalog=ids.map(case_id=>({case_id,config:{scenario:'open_circuit',source_id:'TSURU'},expected:{outcome:'mitigated'}}));
  const runs=[{filename:A,run_id:'a'.repeat(24),mode:'rules',scope:'full',status:'complete',profile:{retrieval_method:'lexical'},compatibility:'current',updated_utc:'2026-12-01T12:00:00Z'},
    {filename:B,run_id:'b'.repeat(24),mode:'rag',scope:'single',status:'blocked',profile:{retrieval_method:'hybrid'},compatibility:'historical',updated_utc:'2026-12-01T13:00:00Z'}];
  const cases=ids.map((case_id,i)=>({case_id,status:['passed','failed','error','unattempted'][i],scenario:i===1?'<img src=x onerror=bad()>':'open_circuit',diagnosis:i<2?'panel_open_circuit':null,outcome:i===0?'mitigated':null,latency_ms:i===0?100:0,failure_reasons:i===1?['actions_correct']:[],error_type:i===2?'TimeoutError':null}));
  if(suite) {
    runs.unshift({...runs[0],filename:'eps_golden_suite_'+'c'.repeat(24)+'.json',mode:'all',scope:'suite'});
    for(const row of cases){row.mode='rag';row.case_key=row.case_id+':rag';}
  }
  if(resolution) {
    runs.unshift({...runs[0],filename:'eps_golden_resolution_'+'c'.repeat(24)+'_retry1.json',mode:'all',scope:'resolution',compatibility:'mixed-model',limitations:['Latest-attempt resolution, not a fresh same-model benchmark.']});
    for(const row of cases){row.mode='rag';row.case_key=row.case_id+':rag';}
  }
  const context=vm.createContext({console,encodeURIComponent,URLSearchParams,performance:{now:()=>0},devicePixelRatio:1,
    document:{hidden:false,getElementById:get,querySelectorAll(q){return q==='[data-view]'||q==='.nav'?nav:q==='.view'?views:[];},addEventListener(n,fn){(listeners[n]??=[]).push(fn);},dispatchEvent(e){for(const fn of listeners[e.type]||[])fn(e);}},
    CustomEvent:class{constructor(type,options){this.type=type;this.detail=options.detail;}},
    window:{addEventListener(){},matchMedia(){return{matches:true};}},setTimeout,clearTimeout,requestAnimationFrame(){},cancelAnimationFrame(){},
    fetch:async(path,options)=>{calls.push({path,options});let data,body;
      if(path==='/api/health')data={status:'ok',detector_available:true,corpus_available:true,llm_configured:true};
      else if(path==='/api/recordings')data=[{id:'TSURU_2021-04-20',injection_allowed:true}];
      else if(['/api/procedures','/api/incidents'].includes(path))data=[];
      else if(path==='/api/results')data={};
      else if(path.startsWith('/api/golden/cases?'))data={cases:catalog,review_status:'Human review pending'};
      else if(path.startsWith('/api/golden/reporting/runs?'))data={runs:empty?[]:runs,ignored_reports:0};
      else if(path.includes('/cases/'))body=caseResponse?await caseResponse(path):'<article>'+path.split('/').pop()+'</article>';
      else if(path.startsWith('/api/golden/reporting/tests/'))body='<article>Not attempted '+path.split('/').pop()+'</article>';
      else if(path.startsWith('/api/golden/reporting/runs/')||path.startsWith('/api/golden/reporting/suites/')||path.startsWith('/api/golden/reporting/resolutions/')){data={...runs.find(r=>path.endsWith(r.filename)),cases,summary:{planned:4,attempted:3,passed:1,failed:1,errors:1,unattempted:1,task_success_rate:1/3,token_usage:{input_tokens:0,output_tokens:0},usage_unknown_trials:1},review_status:'Human review pending',compatibility_reason:'Configuration checked'};if(runResponse)data=await runResponse(data);}
      else throw Error('Unexpected request '+path);
      return{ok:true,json:async()=>data,text:async()=>body};
    }});
  vm.runInContext(fs.readFileSync('web/app.js','utf8'),context);
  if(fs.existsSync('web/report-dashboard.js'))vm.runInContext(fs.readFileSync('web/report-dashboard.js','utf8'),context);
  await flush();
  assert(context.astraReports, 'Report navigation should be available');
  return{get,context,calls,nav,views};
}

test('dashboard and View Test navigation work and only read saved data',async()=>{
  const h=await setup();
  h.nav.find(n=>n.dataset.view==='test-dashboard').onclick();await flush();
  assert.equal(h.get('test-dashboard').hidden,false);
  assert.match(h.get('page-title').textContent,/Test dashboard/i);
  assert.match(h.get('report-case-table').innerHTML,/View Test/);
  h.nav.find(n=>n.dataset.view==='view-test').onclick();await flush();
  assert.equal(h.get('view-test').hidden,false);
  assert.match(h.get('test-detail').innerHTML,/EPS-GOLD-00001/);
  assert(h.calls.every(c=>!c.options?.method || c.options.method==='GET'));
});

test('row selection opens that exact test and keeps report downloads available',async()=>{
  const h=await setup();await h.context.astraReports.openDashboard();
  await h.get('report-case-table').onclick({target:{closest:()=>({dataset:{viewCase:ids[1]}})}});
  assert.equal(h.get('view-test').hidden,false);
  assert.equal(h.get('test-case-select').value,ids[1]);
  assert.match(h.get('test-detail').innerHTML,/EPS-GOLD-00002/);
  assert.match(h.get('test-report-actions').innerHTML,/\/html\?download=true/);
  assert.match(h.get('test-report-actions').innerHTML,/\/json/);
});

test('status and search filters select rows and escape catalog labels',async()=>{
  const h=await setup();await h.context.astraReports.openDashboard();
  assert.doesNotMatch(h.get('report-case-table').innerHTML,/<img/);
  h.get('report-status-filter').value='failed';h.get('report-status-filter').onchange();
  assert.match(h.get('report-case-table').innerHTML,/EPS-GOLD-00002/);
  assert.doesNotMatch(h.get('report-case-table').innerHTML,/EPS-GOLD-00001/);
  h.get('report-search').value='nothing matches';h.get('report-search').oninput();
  assert.match(h.get('report-case-table').innerHTML,/No cases match/);
});

test('historical single and blocked reports remain visible and clearly labeled',async()=>{
  const h=await setup();await h.context.astraReports.openDashboard();
  assert.match(h.get('report-run').innerHTML,/historical/);
  h.get('report-mode').value='rag';await h.get('report-mode').onchange();
  assert.equal(h.get('report-run').value,B);
  assert.match(h.get('report-run-info').textContent,/blocked/);
  assert.match(h.get('report-run-info').textContent,/single/);
});

test('empty saved-run state still allows viewing a test reference',async()=>{
  const h=await setup({empty:true});await h.context.astraReports.openDashboard();
  assert.match(h.get('report-run-info').textContent,/No saved/);
  assert.equal(h.get('report-actions').innerHTML,'');
  h.nav.find(n=>n.dataset.view==='view-test').onclick();await flush();
  assert.match(h.get('test-detail').innerHTML,/Not attempted/);
});

test('default dashboard loads the combined suite',async()=>{
  const h=await setup({empty:true});await h.context.astraReports.openDashboard();
  assert(h.calls.some(c=>c.path==='/api/golden/cases?manifest=eps_golden_development_v2'));
  assert(h.calls.some(c=>c.path==='/api/golden/reporting/runs?manifest=eps_golden_development_v2'));
  assert.equal(h.get('report-actions').innerHTML,'');
});

test('combined suite downloads and case selection preserve the selected mode',async()=>{
  const h=await setup({suite:true});await h.context.astraReports.openDashboard();
  assert.match(h.get('report-actions').innerHTML,/\/suites\/eps_golden_suite_/);
  await h.get('report-case-table').onclick({target:{closest:()=>({dataset:{viewCase:ids[1]+':rag'}})}});
  assert(h.calls.some(c=>c.path.includes('/suites/')&&c.path.endsWith('/cases/'+ids[1]+'?mode=rag')));
  assert.match(h.get('test-report-actions').innerHTML,/\/suites\//);
});

test('latest resolution is selected and View Test uses its exact mode and downloads',async()=>{
  const h=await setup({suite:true,resolution:true});await h.context.astraReports.openDashboard();
  assert.match(h.get('report-run').value,/eps_golden_resolution_/);
  assert.match(h.get('report-actions').innerHTML,/\/resolutions\//);
  assert.match(h.get('report-run-info').textContent,/not a fresh same-model benchmark/);
  await h.get('report-case-table').onclick({target:{closest:()=>({dataset:{viewCase:ids[1]+':rag'}})}});
  assert(h.calls.some(c=>c.path.includes('/resolutions/')&&c.path.endsWith('/cases/'+ids[1]+'?mode=rag')));
  assert.match(h.get('test-report-actions').innerHTML,/\/resolutions\//);
});

test('mode filters retain combined resolutions and display only the selected mode',async()=>{
  const h=await setup({resolution:true});await h.context.astraReports.openDashboard();
  h.get('report-mode').value='rag';await h.get('report-mode').onchange();
  assert.match(h.get('report-run').value,/eps_golden_resolution_/);
  assert.match(h.get('report-case-table').innerHTML,/<td>rag<\/td>/);
});

test('late case response cannot replace the newly selected test',async()=>{
  let resolve,hold=false;
  const h=await setup({caseResponse:path=>hold&&path.endsWith(ids[0])?new Promise(done=>{resolve=done;}):'<article>'+path.split('/').pop()+'</article>'});
  await h.context.astraReports.openDashboard();hold=true;
  h.get('test-case-select').value=ids[0];const old=h.get('test-case-select').onchange();await flush();
  h.get('test-case-select').value=ids[1];await h.get('test-case-select').onchange();
  resolve('<article>OBSOLETE</article>');await old;
  assert.match(h.get('test-detail').innerHTML,/EPS-GOLD-00002/);
  assert.doesNotMatch(h.get('test-detail').innerHTML,/OBSOLETE/);
});

test('late run response cannot change subsequent case requests or downloads',async()=>{
  let resolve,hold=false;
  const h=await setup({runResponse:data=>hold&&data.filename===A?new Promise(done=>{resolve=()=>done(data);}):data});
  await h.context.astraReports.openDashboard();hold=true;
  h.get('report-run').value=A;const old=h.get('report-run').onchange();await flush();
  h.get('report-run').value=B;await h.get('report-run').onchange();
  resolve();await old;
  await h.get('test-case-select').onchange();
  assert.match(h.get('test-report-actions').innerHTML,new RegExp(B));
  assert.match(h.calls.at(-1).path,new RegExp(B));
});
