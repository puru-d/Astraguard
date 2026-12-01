/* Browsing and exporting saved evaluations never submits a test or provider call. */
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  if (!el('test-dashboard')) return;
  const esc = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const root = '/api/golden/reporting';
  const labels = {passed:'Passed', failed:'Failed checks', error:'Execution error', unattempted:'Not attempted'};
  let catalog=[], runs=[], active=null, rows=[], loaded=false, loadingPromise=null;
  let manifestVersion=0, runVersion=0, caseVersion=0, page=0;
  const pageSize=25;
  el('report-manifest').value ||= 'eps_golden_development_v2';
  for (const id of ['report-mode','report-retrieval','report-status-filter']) el(id).value ||= 'all';

  async function request(url, html=false) {
    const response=await fetch(url);
    if (!response.ok) {
      let data; try { data=await response.json(); } catch {}
      throw Error(typeof data?.detail==='string' ? data.detail : 'Could not load the saved result.');
    }
    return html ? response.text() : response.json();
  }
  function error(message='') {
    for (const id of ['report-error','test-error']) { el(id).textContent=message; el(id).hidden=!message; }
  }
  function actions(filename) {
    if (!filename) return '';
    const url=runUrl(filename);
    return `<a class="secondary" href="${url}/html" target="_blank" rel="noreferrer">View report ↗</a><a class="secondary" href="${url}/html?download=true">Download HTML</a><a class="secondary" href="${url}/json">Download JSON</a>`;
  }
  function clearSelection() {
    ++caseVersion;
    el('test-detail').innerHTML='';
    el('test-report-actions').innerHTML='';
  }
  const combined = run => ['suite','resolution'].includes(run?.scope);
  function runUrl(filename) { return root+(filename.startsWith('eps_golden_resolution_')?'/resolutions/':filename.startsWith('eps_golden_suite_')?'/suites/':'/runs/')+encodeURIComponent(filename); }
  function renderSummary(summary) {
    el('report-metrics').innerHTML=[['planned','Planned'],['attempted','Attempted'],['passed','Passed'],['failed','Failed checks'],['errors','Execution errors'],['unattempted','Not attempted']]
      .map(([key,label])=>`<div><span>${label}</span><strong>${esc(summary[key])}</strong></div>`).join('');
    const rate=summary.task_success_rate;
    const usage=summary.token_usage;
    el('report-summary-note').textContent=`Pass rate: ${rate==null?'Not evaluated':(rate*100).toFixed(1)+'%'} (passed / attempted).`+
      (usage?` Known tokens: ${usage.input_tokens} input / ${usage.output_tokens} output. ${summary.usage_unknown_trials} trials with unknown usage.`:'');
  }
  function renderCases() {
    const query=el('report-search').value.trim().toLowerCase(), selectedStatus=el('report-status-filter').value;
    const mode=el('report-mode').value;
    const filtered=rows.filter(row=>(mode==='all'||!row.mode||row.mode===mode)&&(selectedStatus==='all'||row.status===selectedStatus)&&
      [row.case_id,row.mode,row.scenario,row.source_id,row.diagnosis,row.outcome,row.error_type,...(row.failure_reasons||[])].join(' ').toLowerCase().includes(query));
    page=Math.max(0,Math.min(page,Math.ceil(filtered.length/pageSize)-1));
    const visible=filtered.slice(page*pageSize,(page+1)*pageSize);
    el('report-case-table').innerHTML=visible.map(row=>`<tr><td>${esc(row.case_id)}</td><td>${esc(row.mode||active?.mode)}</td><td>${esc(row.scenario)}</td><td><span class="report-badge ${row.status}">${labels[row.status]||'Unknown'}</span></td><td>${esc(row.diagnosis)}</td><td>${esc(row.outcome)}</td><td>${esc(row.latency_ms)}</td><td>${esc(row.error_type||(row.failure_reasons||[]).join(', '))}</td><td><button type="button" class="secondary" data-view-case="${esc(row.case_key||row.case_id)}">View Test</button></td></tr>`).join('')||'<tr><td colspan="9">No cases match these filters.</td></tr>';
    el('report-page-info').textContent=filtered.length?`${page*pageSize+1}–${Math.min((page+1)*pageSize,filtered.length)} of ${filtered.length} ${combined(active)?'executions':'cases'}`:'0 cases';
    el('report-prev').disabled=page===0;
    el('report-next').disabled=(page+1)*pageSize>=filtered.length;
  }
  async function loadCase() {
    const selected=el('test-case-select').value, [id,mode]=selected.split(':'), sequence=++caseVersion;
    el('test-detail').innerHTML='';
    if (!id) { el('test-caption').textContent='Choose a test set from Test Dashboard.'; return; }
    const filename=active?.filename;
    el('test-caption').textContent=filename?`${active.mode} · ${active.scope} · ${active.status} · ${active.compatibility}. Downloads contain this saved run.`:'Reference only · no saved result selected.';
    el('test-report-actions').innerHTML=actions(filename);
    el('test-loading').hidden=false;
    error();
    const url=filename?`${runUrl(filename)}/cases/${encodeURIComponent(id)}${combined(active)?'?mode='+encodeURIComponent(mode||'rules'):''}`:
      `${root}/tests/${encodeURIComponent(el('report-manifest').value)}/${encodeURIComponent(id)}`;
    try {
      const html=await request(url,true);
      if (sequence===caseVersion) el('test-detail').innerHTML=html;
    } catch (e) { if (sequence===caseVersion) error(e.message); }
    finally { if (sequence===caseVersion) el('test-loading').hidden=true; }
  }
  async function loadRun(caseId) {
    const sequence=++runVersion, filename=el('report-run').value;
    clearSelection(); active=null; rows=[]; page=0;
    el('report-actions').innerHTML=''; el('report-metrics').innerHTML='';
    el('report-summary-note').textContent='';
    el('report-run-info').textContent='Loading saved results…';
    el('report-case-table').innerHTML='<tr><td colspan="8">Loading saved results…</td></tr>';
    el('test-case-select').disabled=true; el('test-case-select').innerHTML=''; el('test-case-select').value='';
    error();
    try {
      const result=filename?await request(runUrl(filename)):null;
      if (sequence!==runVersion) return;
      active=result;
      rows=active?active.cases:catalog.map(c=>({case_id:c.case_id,scenario:c.config.scenario,source_id:c.config.source_id,status:'unattempted'}));
      if (active) {
        el('report-run-info').textContent=`${active.mode} · ${active.scope} · ${active.status} · ${active.profile?.retrieval_method} · ${active.updated_utc||'Date unknown'} · ${active.compatibility}: ${active.compatibility_reason||''}${active.blocker?' · Blocked: '+active.blocker:''}`;
        if (active.scope==='resolution') el('report-run-info').textContent += ' '+(active.limitations||[]).join(' ');
        renderSummary(active.summary);
      } else {
        el('report-run-info').textContent='No saved run selected for these filters. Test references are available below.';
        renderSummary({planned:rows.length,attempted:0,passed:0,failed:0,errors:0,unattempted:rows.length,task_success_rate:null});
      }
      el('report-review').textContent=active?.review_status||'Human label and evidence review pending.';
      el('report-actions').innerHTML=actions(active?.filename);
      el('test-case-select').innerHTML=rows.map(row=>`<option value="${esc(row.case_key||row.case_id)}">${esc(row.case_id)}${row.mode?' · '+esc(row.mode):''} · ${labels[row.status]||'Unknown'}</option>`).join('');
      el('test-case-select').value=rows.some(row=>(row.case_key||row.case_id)===caseId)?caseId:rows[0]?.case_key||rows[0]?.case_id||'';
      el('test-case-select').disabled=!rows.length;
      renderCases();
      await loadCase();
    } catch (e) {
      if (sequence===runVersion) { active=null; error(e.message); el('report-run-info').textContent='Saved results could not be loaded.'; el('report-case-table').innerHTML=''; }
    }
  }
  async function filterRuns({filename,caseId,referenceOnly=false}={}) {
    const mode=el('report-mode').value, retrieval=el('report-retrieval').value;
    const available=runs.filter(run=>(mode==='all'||run.mode===mode||combined(run))&&(retrieval==='all'||run.profile?.retrieval_method===retrieval));
    const previous=filename||el('report-run').value;
    const chosen=referenceOnly?null:(filename?available.find(run=>run.filename===filename):null)||
      available.find(run=>run.scope==='resolution')||available.find(run=>run.filename===previous)||
      available.find(run=>run.scope==='suite'&&run.compatibility==='current')||
      available.find(run=>run.scope==='full'&&run.status==='complete'&&run.compatibility==='current')||available[0];
    el('report-run').innerHTML='<option value="">Reference only / no run</option>'+available.map(run=>`<option value="${esc(run.filename)}">${esc(run.mode)} · ${esc(run.scope)} · ${esc(run.status)} · ${esc(run.profile?.retrieval_method)} · ${esc(run.updated_utc)} · ${esc(run.compatibility)}</option>`).join('');
    el('report-run').value=chosen?.filename||''; el('report-run').disabled=!available.length;
    await loadRun(caseId);
  }
  async function loadManifest(options={}) {
    const sequence=++manifestVersion;
    ++runVersion; clearSelection(); loaded=false; active=null; catalog=[]; runs=[]; rows=[];
    el('report-run').disabled=true; el('test-case-select').disabled=true;
    el('report-actions').innerHTML=''; el('report-metrics').innerHTML=''; el('report-case-table').innerHTML='';
    el('report-run-info').textContent='Loading test set…'; el('report-summary-note').textContent='';
    error();
    try {
      const manifest=encodeURIComponent(el('report-manifest').value);
      const [cases,saved]=await Promise.all([request('/api/golden/cases?manifest='+manifest),request(root+'/runs?manifest='+manifest)]);
      if (sequence!==manifestVersion) return;
      catalog=cases.cases; runs=saved.runs; loaded=true;
      el('report-catalog-note').textContent='Active v2 suite — expected-unknown cases are excluded; unexpected unknown model answers still count as failures. '+
        (saved.ignored_reports?`${saved.ignored_reports} malformed reports could not be displayed.`:'Historical snapshots are labeled separately from the current comparison.');
      if (options.filename) {
        const run=runs.find(run=>run.filename===options.filename);
        if (run) { el('report-mode').value=run.mode; el('report-retrieval').value=run.profile.retrieval_method; }
      }
      await filterRuns(options);
    } catch (e) { if (sequence===manifestVersion) { error(e.message); el('report-run-info').textContent='The test set could not be loaded. Use Refresh to retry.'; } }
  }
  function refresh(options={}) {
    const promise=loadManifest(options); loadingPromise=promise;
    return promise.finally(()=>{if (loadingPromise===promise) loadingPromise=null;});
  }
  function ensure() { return loaded?Promise.resolve():loadingPromise||refresh(); }
  async function openDashboard(options={}) {
    globalThis.astraNavigate('test-dashboard');
    if (options.filename) {
      el('report-mode').value=el('report-retrieval').value='all';
      await refresh(options);
    } else await ensure();
  }
  async function openTest({manifest,caseId,filename}) {
    el('report-manifest').value='eps_golden_development_v2';
    el('report-mode').value=el('report-retrieval').value='all';
    await refresh({filename,caseId,referenceOnly:!filename});
    globalThis.astraNavigate('view-test');
  }
  globalThis.astraReports={openDashboard,openTest};
  document.addEventListener('astraguard:viewchange', async event=>{
    if (['test-dashboard','view-test'].includes(event.detail)) await ensure();
  });
  el('report-manifest').onchange=()=>refresh();
  el('report-refresh').onclick=()=>refresh();
  for (const id of ['report-mode','report-retrieval']) el(id).onchange=()=>filterRuns();
  el('report-run').onchange=()=>loadRun();
  el('report-status-filter').onchange=el('report-search').oninput=()=>{page=0;renderCases();};
  el('report-prev').onclick=()=>{page--;renderCases();};
  el('report-next').onclick=()=>{page++;renderCases();};
  el('report-case-table').onclick=async event=>{
    const button=event.target.closest('[data-view-case]');
    if (!button) return;
    el('test-case-select').value=button.dataset.viewCase;
    globalThis.astraNavigate('view-test');
    await loadCase();
  };
  el('test-case-select').onchange=loadCase;
  el('test-back').onclick=openDashboard;
})();
