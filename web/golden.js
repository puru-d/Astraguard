/* EPS golden evaluation is independent of operational replay state. */
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  if (!el('golden-manifest')) return;
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let catalog = [], reportList = [], loading = 0, selection = 0, busy = false;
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
    el('golden-run').disabled = busy || !catalog.length;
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
    el('golden-reports').innerHTML = reportList.map(r => `<li><a href="/api/golden/reports/${encodeURIComponent(r.filename)}" target="_blank" rel="noreferrer">${escape(r.mode)} · ${escape(r.scope)} · ${escape(r.status)} · ${escape(r.updated_utc)}</a></li>`).join('') || '<li>No reports for this manifest and current code/profile.</li>';
  }
  async function refresh() {
    const sequence = ++loading, name = el('golden-manifest').value;
    clearResult(); reportList = [];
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
      el('golden-job').textContent = 'Single-case evaluation: '+job.status+(job.error_type ? ' · '+job.error_type : '')+(job.blocker ? ' · '+job.blocker : '');
      if (['running','starting'].includes(job.status)) { setTimeout(()=>poll(identifier), 2000); return; }
      busy=false; controls(); await refresh();
    } catch (e) { busy=false; controls(); error(e.message+'; the server job may still be running.'); }
  }
  el('golden-run').onclick = async () => {
    if (busy) return;
    const paid = el('golden-mode').value !== 'rules' || el('golden-retrieval').value !== 'lexical';
    if (paid && !el('golden-paid').checked) { error('Confirm paid chat/embedding service use before running.'); return; }
    busy=true; controls(); error();
    try {
      const job = await request('/api/golden/evaluations', {
        manifest:el('golden-manifest').value, case_id:el('golden-case').value,
        mode:el('golden-mode').value, retrieval_method:el('golden-retrieval').value,
        paid_confirmed:el('golden-paid').checked});
      el('golden-job').textContent = 'Single-case evaluation: '+job.status;
      setTimeout(()=>poll(job.evaluation_id),2000);
    } catch (e) { busy=false; controls(); error(e.message); }
  };
  el('golden-inspect').onclick = async () => {
    const id=el('golden-case').value, mode=el('golden-mode').value, retrieval=el('golden-retrieval').value;
    clearResult();
    const sequence=selection;
    const reports=reportList.filter(r=>r.mode === mode && r.profile?.retrieval_method === retrieval &&
      r.profile.allow_retrieval_fallback === false && r.planned_case_ids.includes(id))
      .sort((a,b)=>(Date.parse(b.updated_utc)||0)-(Date.parse(a.updated_utc)||0));
    if (!reports.length) { el('golden-result').textContent='Not evaluated for this case, mode and retrieval profile.'; return; }
    try {
      for (const report of reports) {
        const result=await request('/api/golden/reports/'+encodeURIComponent(report.filename));
        if (sequence !== selection) return;
        const row=result.rows.find(r=>r.case_id === id);
        if (row) { el('golden-result').textContent=JSON.stringify(row,null,2); return; }
      }
      el('golden-result').textContent=JSON.stringify({status:'Not attempted'},null,2);
    } catch (e) { if (sequence === selection) error(e.message); }
  };
  el('golden-manifest').onchange=refresh;
  el('golden-case').onchange=caseDetail;
  el('golden-mode').onchange=clearResult;
  el('golden-retrieval').onchange=clearResult;
  el('golden-refresh').onclick=refresh;
  refresh(); // Read-only: never starts an evaluation or contacts a model.
})();
