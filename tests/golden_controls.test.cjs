const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), vm = require('node:vm');

async function setup({fullReports=[], singleReports=[], results={}, reportResponse, artifactError=null}={}) {
  const elements = new Map();
  const get = id => {
    if (!elements.has(id)) elements.set(id, {value:'',checked:false,disabled:false,textContent:'',innerHTML:'',hidden:false});
    return elements.get(id);
  };
  get('golden-manifest').value = 'eps_golden_paired_v1';
  get('golden-mode').value = 'rules';
  get('golden-retrieval').value = 'lexical';
  const calls = [], timers = [];
  const context = vm.createContext({console, encodeURIComponent,
    document:{getElementById:get},
    setTimeout:fn => {timers.push(fn); return timers.length;}, clearTimeout:()=>{},
    fetch:async (path, options) => {
      calls.push({path, body:options?.body && JSON.parse(options.body)});
      let data;
      if (path.startsWith('/api/golden/cases?')) data = {review_status:'Human review pending',cases:[{
        case_id:'EPS-GOLD-00001', config:{scenario:'<img src=x onerror=bad()>',source_id:'TSURU'},
        expected:{outcome:'mitigated'}, review_status:'pending'}]};
      else if (path.startsWith('/api/golden/reports?')) data = {planned:100, profile:{retrieval_method:'lexical'},
        modes:Object.fromEntries(['rules','rag','deepagents'].map(mode=>[mode,{attempted:mode==='rules'?100:0,planned:100,
          passed:mode==='rules'?37:0,errors:0,status:mode==='rules'?'complete':'pending',
          token_usage:{input_tokens:0,output_tokens:0},usage_unknown_trials:0}])),
        matched:Object.fromEntries(['rules','rag','deepagents'].map(mode=>[mode,{attempted:0,passed:0}])),
        full_reports:fullReports,single_case_reports:singleReports,ignored_reports:0,artifact_error:artifactError};
      else if (path.startsWith('/api/golden/reports/')) data = reportResponse
        ? await reportResponse(path) : results[path.split('/').pop()];
      else if (path==='/api/golden/evaluations') data={evaluation_id:'a'.repeat(32),status:'running'};
      else if (path.startsWith('/api/golden/evaluations/')) data={status:'complete'};
      else throw Error('Unexpected URL '+path);
      return {ok:true,json:async()=>data};
    }});
  const source=fs.existsSync('web/golden.js')?fs.readFileSync('web/golden.js','utf8'):'';
  vm.runInContext(source,context);
  await new Promise(setImmediate);
  get('golden-case').value='EPS-GOLD-00001';
  return {get,calls,timers};
}

test('page loads catalogs only and keeps unmatched paid results pending',async()=>{
  const h=await setup();
  assert.equal(h.calls.filter(c=>c.body).length,0);
  assert.match(h.get('golden-summary').innerHTML,/37 \/ 100/);
  assert.match(h.get('golden-summary').innerHTML,/Not evaluated/);
  assert.match(h.get('golden-status').textContent,/0\/100/);
});
test('untrusted catalog labels are escaped',async()=>{
  const h=await setup();
  assert.doesNotMatch(h.get('golden-case').innerHTML,/<img/);
  assert.match(h.get('golden-case').innerHTML,/&lt;img/);
});
test('paid mode cannot submit until explicitly confirmed',async()=>{
  const h=await setup(); h.get('golden-mode').value='rag';
  assert.equal(typeof h.get('golden-run').onclick,'function');
  await h.get('golden-run').onclick();
  assert.equal(h.calls.filter(c=>c.body).length,0);
  assert.match(h.get('golden-error').textContent,/confirm/i);
  h.get('golden-paid').checked=true;
  await h.get('golden-run').onclick();
  const post=h.calls.find(c=>c.body);
  assert.equal(post.body.mode,'rag'); assert.equal(post.body.paid_confirmed,true);
  assert.equal(h.get('golden-run').disabled,true);
  await h.timers.shift()();
  assert.equal(h.get('golden-run').disabled,false);
});
test('semantic Rules retrieval also requires paid confirmation',async()=>{
  const h=await setup(); h.get('golden-retrieval').value='semantic';
  assert.equal(typeof h.get('golden-run').onclick,'function');
  await h.get('golden-run').onclick();
  assert.equal(h.calls.filter(c=>c.body).length,0);
});

function savedReport(filename, retrieval, updated, scope='full', mode='rules', id='EPS-GOLD-00001') {
  return {filename, mode, scope, status:'complete', planned_case_ids:[id],
    profile:{retrieval_method:retrieval, allow_retrieval_fallback:false}, updated_utc:updated};
}

for (const latestScope of ['full', 'single']) {
  test(`inspect chooses the latest exact profile/mode/case across scopes (${latestScope})`,async()=>{
    const full=savedReport('full.json','semantic',latestScope==='full'?'2026-11-30T12:00:00Z':'2026-11-30T11:00:00Z');
    const single=savedReport('single.json','semantic',latestScope==='single'?'2026-11-30T12:00:00Z':'2026-11-30T11:00:00Z','single');
    const h=await setup({fullReports:[savedReport('lexical.json','lexical','2026-11-30T13:00:00Z'),full],
      singleReports:[savedReport('other-case.json','semantic','2026-11-30T14:00:00Z','single','rules','EPS-GOLD-00002'),
        savedReport('other-mode.json','semantic','2026-11-30T14:00:00Z','single','rag'),single],
      results:Object.fromEntries(['full','single','lexical','other-case','other-mode'].map(name=>[
        name+'.json',{rows:[{case_id:'EPS-GOLD-00001',observed:name}]}]))});
    h.get('golden-retrieval').value='semantic';
    await h.get('golden-inspect').onclick();
    assert.equal(JSON.parse(h.get('golden-result').textContent).observed,latestScope);
  });
}

test('inspect does not fall back to a saved result from another retrieval profile',async()=>{
  const h=await setup({fullReports:[savedReport('lexical.json','lexical','2026-11-30T12:00:00Z')],
    results:{'lexical.json':{rows:[{case_id:'EPS-GOLD-00001',observed:'lexical'}]}}});
  h.get('golden-retrieval').value='semantic';
  await h.get('golden-inspect').onclick();
  assert.match(h.get('golden-result').textContent,/Not evaluated/);
  assert.equal(h.calls.filter(call=>call.path.startsWith('/api/golden/reports/')).length,0);
});

test('an unattempted newer full run does not hide an applicable single-case result',async()=>{
  const h=await setup({fullReports:[savedReport('pending.json','lexical','2026-11-30T13:00:00Z')],
    singleReports:[savedReport('single.json','lexical','2026-11-30T12:00:00Z','single')],
    results:{'pending.json':{rows:[]},'single.json':{rows:[{case_id:'EPS-GOLD-00001',observed:'single'}]}}});
  await h.get('golden-inspect').onclick();
  assert.equal(JSON.parse(h.get('golden-result').textContent).observed,'single');
});

for (const control of ['golden-mode','golden-retrieval']) {
  test(`${control} changes clear the obsolete selected result`,async()=>{
    const h=await setup({fullReports:[savedReport('lexical.json','lexical','2026-11-30T12:00:00Z')],
      results:{'lexical.json':{rows:[{case_id:'EPS-GOLD-00001',observed:'lexical'}]}}});
    await h.get('golden-inspect').onclick();
    assert.equal(JSON.parse(h.get('golden-result').textContent).observed,'lexical');
    h.get(control).value=control==='golden-mode'?'rag':'semantic';
    h.get(control).onchange?.();
    assert.equal(h.get('golden-result').textContent,'');
  });

  test(`${control} changes prevent an in-flight old inspection from rendering`,async()=>{
    let resolve;
    const response=new Promise(done=>{resolve=done;});
    const h=await setup({fullReports:[savedReport('lexical.json','lexical','2026-11-30T12:00:00Z')],
      reportResponse:()=>response});
    const inspection=h.get('golden-inspect').onclick();
    h.get(control).value=control==='golden-mode'?'rag':'semantic';
    h.get(control).onchange?.();
    resolve({rows:[{case_id:'EPS-GOLD-00001',observed:'obsolete'}]});
    await inspection;
    assert.equal(h.get('golden-result').textContent,'');
  });
}

test('artifact exclusion reason is visible in the shipped report view',async()=>{
  const h=await setup({artifactError:'Golden artifact checksum mismatch: models/eps_v2/models.pkl'});
  assert.match(h.get('golden-status').textContent,/Golden artifact checksum mismatch: models\/eps_v2\/models.pkl/);
});
