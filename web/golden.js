/* EPS golden evaluation is independent of operational replay state. */
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  if (!el('golden-manifest')) return;
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let catalog = [], reportList = [], loading = 0, selection = 0, busy = false, refreshTimer, runLabel='Single-case evaluation';
  let selectedResolution=null, selectedSuite=null;
  el('golden-manifest').value ||= 'eps_golden_development_v2';
  async function request(path, body) {
    const response = await fetch(path, body === undefined ? {} : {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const data = await response.json();
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Evaluation request failed');
    return data;
  }
  function error(message = '') { el('golden-error').textContent = message; }
  function clearResult() {
    ++selection;
    el('golden-result').textContent = '';
  }
  function caseDetail() {
    const selected = catalog.find(c => c.case_id === el('golden-case').value);
    el('golden-reference').textContent = selected ? JSON.stringify(selected, null, 2) : 'Choose a case.';
    clearResult();
  }
  function controls() {
    for (const id of ['golden-run','golden-run-mode','golden-run-all']) el(id).disabled = busy || !catalog.length;
    for (const id of ['golden-manifest','golden-case','golden-mode','golden-retrieval','golden-paid']) el(id).disabled = busy;
  }
  function renderReports(data) {
    let rows = '';
    for (const mode of ['rules','rag','deepagents']) {
      const r = data.modes[mode], matched = data.matched[mode];
      const usage = r.attempted ? `${r.token_usage.input_tokens} / ${r.token_usage.output_tokens}${r.usage_unknown_trials ? ` (${r.usage_unknown_trials} unknown trials)` : ''}` : '—';
      rows += `<tr><td>${escape(mode)}</td><td>${r.attempted} / ${r.planned}</td><td>${r.errors}</td><td>${r.attempted ? `${r.passed} / ${r.attempted}` : '—'}</td><td>${matched.attempted ? `${matched.passed} / ${matched.attempted}` : '—'}</td><td>${escape(usage)}</td><td>${escape(r.attempted || r.status === 'blocked' ? r.status : 'Not evaluated')}${r.blocker ? ' · '+escape(r.blocker) : ''}</td></tr>`;
    }
    el('golden-summary').innerHTML = '<div class="table-wrap"><table><thead><tr><th>Mode</th><th>Attempted / planned</th><th>Errors</th><th>Passed / attempted</th><th>Matched passes / attempts</th><th>Input / output tokens</th><th>State</th></tr></thead><tbody>'+rows+'</tbody></table></div>';
    el('golden-status').textContent = `${data.matched.rules.attempted}/${data.planned} cases attempted by all three modes. Retrieval: ${data.profile.retrieval_method}. Human label review pending.${data.ignored_reports ? ` ${data.ignored_reports} incompatible or malformed reports excluded.` : ''}`;
    if (data.artifact_error) el('golden-status').textContent += ' '+data.artifact_error;
    reportList = [...data.full_reports, ...data.single_case_reports];
    selectedResolution=data.result_basis==='latest_attempt_resolution'?(data.resolution_reports||[])[0]:null;
    const suite=selectedResolution||(data.suite_reports||[])[0];
    selectedSuite=suite;
    const suiteUrl=suite?'/api/golden/reporting/'+(selectedResolution?'resolutions/':'suites/')+encodeURIComponent(suite.filename):null;
    el('golden-suite-downloads').innerHTML=suiteUrl?`<button type="button" data-golden-dashboard="${escape(suite.filename)}" class="secondary">Test Dashboard</button><a class="secondary" href="${suiteUrl}/html" target="_blank" rel="noreferrer">View whole-suite report ↗</a><a class="secondary" href="${suiteUrl}/html?download=true">Download whole-suite HTML</a><a class="secondary" href="${suiteUrl}/json">Download whole-suite JSON</a>`:'';
    if (suite) el('golden-status').textContent += ` Suite: ${suite.status}; ${suite.summary.attempted}/${suite.summary.planned} executions saved.`;
    if (selectedResolution) el('golden-status').textContent += ` Latest-attempt resolution; first-pass execution errors: ${data.first_pass_summary.errors}. `+(data.limitations||[]).join(' ');
    if (Object.values(data.modes).some(mode=>mode.status==='running')) refreshTimer=setTimeout(refresh,3000);
    const saved=[...(data.resolution_reports||[]),...(data.suite_reports||[]),...reportList];
    el('golden-reports').innerHTML = saved.map(r => { const kind=r.filename.startsWith('eps_golden_resolution_')?'resolutions':r.filename.startsWith('eps_golden_suite_')?'suites':'runs'; const url='/api/golden/reporting/'+kind+'/'+encodeURIComponent(r.filename); return `<li>${escape(r.mode||'all')} · ${escape(r.scope||'suite')} · ${escape(r.status)} · ${escape(r.updated_utc)}<div class="report-actions"><button type="button" class="secondary" data-golden-dashboard="${escape(r.filename)}">Test Dashboard</button><a class="secondary" href="${url}/html" target="_blank" rel="noreferrer">View report ↗</a><a class="secondary" href="${url}/html?download=true">Download HTML</a><a class="secondary" href="${url}/json">Download JSON</a></div></li>`; }).join('') || '<li>No reports for this manifest and current code/profile. Browse Test Dashboard for historical saved runs.</li>';
  }
  async function refresh() {
    clearTimeout(refreshTimer);
    const sequence = ++loading, name = el('golden-manifest').value;
    clearResult(); reportList = []; selectedResolution=null; selectedSuite=null; catalog = []; controls();
    try {
      const [cases, reports] = await Promise.all([
        request('/api/golden/cases?manifest='+encodeURIComponent(name)),
        request('/api/golden/reports?manifest='+encodeURIComponent(name))]);
      if (sequence !== loading) return;
      catalog = cases.cases;
      const previous = el('golden-case').value;
      el('golden-case').innerHTML = catalog.map(c => `<option value="${escape(c.case_id)}">${escape(c.case_id)} · ${escape(c.config.scenario)} · ${escape(c.config.source_id)}</option>`).join('');
      el('golden-case').value = catalog.some(c=>c.case_id === previous) ? previous : catalog[0]?.case_id || '';
      el('golden-review').textContent = cases.review_status;
      caseDetail(); renderReports(reports); error();
    } catch (e) { if (sequence === loading) { catalog=[]; error(e.message); } }
    controls();
  }
  async function poll(identifier) {
    try {
      const job = await request('/api/golden/evaluations/'+encodeURIComponent(identifier));
      el('golden-job').textContent = runLabel+': '+job.status+(job.summary?` · ${job.summary.attempted}/${job.summary.planned} executions saved`:'')+
        (job.modes?' · '+Object.entries(job.modes).map(([mode,value])=>`${mode}: ${value.attempted}/${value.planned}`).join(' · '):'')+
        (job.error_type ? ' · '+job.error_type : '')+(job.blocker ? ' · '+job.blocker : '');
      if (job.summary) await refresh();
      if (['running','starting'].includes(job.status)) { setTimeout(()=>poll(identifier), 2000); return; }
      busy=false; controls(); await refresh();
    } catch (e) { busy=false; controls(); error(e.message+'; the server job may still be running.'); }
  }
  async function startRun(caseId, mode) {
    if (busy || !catalog.length) return;
    const paid = mode !== 'rules' || el('golden-retrieval').value !== 'lexical';
    if (paid && !el('golden-paid').checked) { error('Confirm paid chat/embedding service use before running.'); return; }
    busy=true; controls(); error();
    runLabel=caseId?'Single-case evaluation':'Full-suite evaluation';
    try {
      const job = await request('/api/golden/evaluations', {
        manifest:el('golden-manifest').value, ...(caseId?{case_id:caseId}:{}),
        mode, retrieval_method:el('golden-retrieval').value,
        paid_confirmed:el('golden-paid').checked});
      el('golden-job').textContent = runLabel+': '+job.status;
      setTimeout(()=>poll(job.evaluation_id),2000);
    } catch (e) { busy=false; controls(); error(e.message); }
  }
  el('golden-run').onclick=()=>startRun(el('golden-case').value,el('golden-mode').value);
  el('golden-run-mode').onclick=()=>startRun(undefined,el('golden-mode').value);
  el('golden-run-all').onclick=()=>startRun(undefined,'all');
  el('golden-inspect').onclick = async () => {
    const id=el('golden-case').value, mode=el('golden-mode').value, retrieval=el('golden-retrieval').value;
    clearResult();
    const sequence=selection;
    const openTest = filename => globalThis.astraReports?.openTest({manifest:el('golden-manifest').value,caseId:id,filename});
    if (selectedResolution?.profile?.retrieval_method===retrieval) {
      try {
        const filename=selectedResolution.filename;
        const result=await request('/api/golden/reporting/resolutions/'+encodeURIComponent(filename));
        if (sequence!==selection) return;
        const row=result.cases.find(row=>row.case_id===id&&row.mode===mode);
        if (row) {
          el('golden-result').textContent=JSON.stringify(row,null,2);
          await globalThis.astraReports?.openTest({manifest:el('golden-manifest').value,caseId:row.case_key,filename});
          return;
        }
      } catch (e) { if (sequence===selection) error(e.message); return; }
    }
    const reports=reportList.filter(r=>r.mode === mode && r.profile?.retrieval_method === retrieval &&
      r.profile.allow_retrieval_fallback === false && r.planned_case_ids.includes(id))
      .sort((a,b)=>(Date.parse(b.updated_utc)||0)-(Date.parse(a.updated_utc)||0));
    if (!reports.length) { el('golden-result').textContent='Not evaluated for this case, mode and retrieval profile.'; await openTest(); return; }
    try {
      for (const report of reports) {
        const result=await request('/api/golden/reports/'+encodeURIComponent(report.filename));
        if (sequence !== selection) return;
        const row=result.rows.find(r=>r.case_id === id);
        if (row) { el('golden-result').textContent=JSON.stringify(row,null,2); await openTest(report.filename); return; }
      }
      el('golden-result').textContent=JSON.stringify({status:'Not attempted'},null,2);
      await openTest();
    } catch (e) { if (sequence === selection) error(e.message); }
  };
  el('golden-manifest').onchange=refresh;
  el('golden-case').onchange=caseDetail;
  el('golden-mode').onchange=clearResult;
  el('golden-retrieval').onchange=clearResult;
  el('golden-refresh').onclick=refresh;
  el('golden-dashboard').onclick=()=>globalThis.astraReports?.openDashboard(selectedSuite?{filename:selectedSuite.filename}:{});
  for (const id of ['golden-suite-downloads','golden-reports']) el(id).onclick=event=>{
    const button=event.target.closest('[data-golden-dashboard]');
    if (button) return globalThis.astraReports?.openDashboard({filename:button.dataset.goldenDashboard});
  };
  refresh(); // Read-only: never starts an evaluation or contacts a model.
})();
