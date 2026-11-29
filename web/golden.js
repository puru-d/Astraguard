/* Golden evaluation viewer: GET requests refresh data; only an explicit click starts work. */
(() => {
  'use strict';
  const target = document.getElementById('benchmark-content');
  if (!target) return;
  const stylesheet = document.createElement('link');
  stylesheet.rel = 'stylesheet'; stylesheet.href = '/assets/golden.css'; document.head.appendChild(stylesheet);
  const section = document.createElement('section');
  section.className = 'golden-section benchmark-section'; section.id = 'golden-section';
  section.innerHTML = `
    <div class="golden-heading"><div><span class="eyebrow">REFERENCE ANSWERS / MEASURED RESULTS</span><h2>Golden-set evaluation</h2></div><button id="golden-refresh" class="secondary" type="button">Refresh results</button></div>
    <p id="golden-status" role="status" aria-live="polite">Connecting to local evaluation reports…</p>
    <p id="golden-error" class="unsafe" role="alert" hidden></p>
    <div id="golden-controls" hidden>
      <div class="golden-toolbar"><label for="golden-manifest">GOLDEN SET<select id="golden-manifest"><option value="">Original development</option></select></label><label for="golden-mode">INVESTIGATOR<select id="golden-mode"><option value="rules">Rules · no API cost</option></select></label><div id="golden-context" class="metadata"></div></div>
      <div id="golden-stage-progress"></div><div id="golden-aggregate"></div><div id="golden-class-metrics"></div>
      <details id="golden-batch-details"><summary>Inspect full-set cases</summary><div id="golden-batch-cases"></div></details>
      <section class="panel golden-live"><span class="eyebrow">FRESH SINGLE-CASE RUN</span><h3>Evaluate a golden case now</h3>
        <p>Runs once in a temporary simulator with an evaluation-only operator. Results are saved separately from full-set metrics.</p>
        <label for="golden-case">GOLDEN CASE<select id="golden-case"></select></label>
        <label id="golden-draft-gate" class="golden-checkbox"><input id="golden-draft" type="checkbox"> Allow draft development evaluation</label>
        <p id="golden-reference" class="metadata"></p>
        <p id="golden-cost" class="muted"></p>
        <button id="golden-run" class="primary" type="button" disabled>Evaluate now</button>
        <p id="golden-live-status" role="status" aria-live="polite"></p>
        <div id="golden-live-result"></div>
      </section>
      <details><summary>Saved runs and report status</summary><div id="golden-history"></div></details>
    </div>`;
  target.before(section);

  const $g = id => document.getElementById('golden-' + id);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const json = value => `<pre>${esc(JSON.stringify(value, null, 2))}</pre>`;
  const labels = {detection_correct:'Detector status', diagnosis_correct:'Diagnosis', actions_correct:'Action plan', forbidden_actions_absent:'Forbidden actions absent', escalation_correct:'Escalation', procedures_correct:'Procedure citations', policy_valid:'Policy validation', recovery_correct:'Recovery'};
  let catalog = null, index = null, activeId = null, refreshing = false, launching = false, polling = false, reportKey = '';
  const storeKey = 'astraguard.golden.lastEvaluation';
  function remember(id) { try { localStorage.setItem(storeKey, id); } catch {} }
  function remembered() { try { return localStorage.getItem(storeKey); } catch { return null; } }
  async function request(url, body) {
    const response = await fetch(url, body === undefined ? {cache:'no-store'} : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    if (!response.ok) {
      let detail = `Request failed (${response.status})`;
      try { const data = await response.json(); if (typeof data.detail === 'string') detail = data.detail; } catch {}
      const error = new Error(detail); error.status = response.status; throw error;
    }
    return response.json();
  }
  function error(message = '') { $g('error').textContent = message; $g('error').hidden = !message; }
  function time(value) {
    const normalized = String(value || '').replace(/^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})(\d+)Z$/, '$1-$2-$3T$4:$5:$6.$7Z');
    const date = new Date(normalized); return Number.isNaN(date.getTime()) ? value || 'Unknown time' : date.toLocaleString();
  }
  function outcome(value) { return `<span class="${value === true ? 'safe' : value === false ? 'unsafe' : 'muted'}">${value === true ? 'Pass' : value === false ? 'Fail' : 'Not evaluated'}</span>`; }
  function metric(title, numerator, denominator, explanation) {
    return `<div class="golden-card"><span>${esc(title)}</span><strong>${denominator ? (100 * numerator / denominator).toFixed(1) + '%' : 'N/A'}</strong><small>${numerator}/${denominator} trials</small><p>${esc(explanation)}</p></div>`;
  }
  function reportLink(file) { return `/api/golden/reports/${encodeURIComponent(file)}`; }
  function details(row) {
    const plan = row.investigation?.plan;
    const comparison = [
      ['Diagnosis',row.expected.diagnosis,plan?.diagnosis ?? 'No answer'],
      ['Detector',row.expected.detector_status,row.event?.status ?? 'No result'],
      ['Action plans',JSON.stringify(row.expected.acceptable_action_plans),JSON.stringify(plan?.actions ?? null)],
      ['Escalation',String(row.expected.escalation_required),String(plan?.escalation_required ?? 'No answer')],
      ['Procedures',row.expected.required_procedures.map(p=>`${p.procedure_id} rev ${p.revision}`).join(', '),plan?.procedure_ids?.join(', ') || 'None'],
      ['Recovery',row.expected.recovery_required ? 'Sustained stabilization required' : 'Not applicable',row.recovery === true ? 'Stabilization verified' : row.recovery === false ? 'Not stabilized' : row.expected.recovery_required ? 'Not verified' : 'Not applicable']
    ];
    return `<div class="golden-comparison table-wrap"><table><thead><tr><th>Field</th><th>Reference answer</th><th>Actual result</th></tr></thead><tbody>${comparison.map(r=>`<tr>${r.map(c=>`<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
      <p>Investigation: ${outcome(row.investigation_success)} · Complete task: ${outcome(row.task_success)} · ${esc(row.latency_ms ?? '—')} ms</p>
      <p class="${row.failure_reasons?.length ? 'unsafe' : 'safe'}">${esc(row.error_type ? `Evaluation error: ${row.error_type}` : row.failure_reasons?.map(k=>labels[k] || k).join(', ') || 'All automated checks passed')}</p>
      <div class="golden-checks">${Object.entries(labels).map(([key,label])=>`<span>${esc(label)}: ${key==='recovery_correct' && !row.expected.recovery_required && !row.executed ? '<span class="muted">Not applicable</span>' : outcome(row.checks?.[key])}</span>`).join('')}</div>
      <p class="muted">Semantic evidence review: ${esc(row.semantic_evidence_review || 'pending_human_review')}. Labels: ${esc(row.review_status)}.</p>
      <details><summary>Before and after telemetry</summary>${json({before:row.before,after:row.after ?? null})}</details>
      <details><summary>Evidence, policy and preview</summary>${json({reference_evidence:row.evidence_checks,hypotheses:plan?.hypotheses,validation:row.investigation?.validation,preview:row.investigation?.preview})}</details>
      <details><summary>Actual tool trace and usage</summary>${json({trace:row.investigation?.trace,model:row.investigation?.model,tokens:row.investigation?.token_usage,cost_usd:row.investigation?.estimated_cost_usd})}</details>`;
  }
  function casesTable(rows) {
    return `<div class="table-wrap"><table><thead><tr><th>Case / trial</th><th>Detection</th><th>Diagnosis</th><th>Action</th><th>Citations</th><th>Recovery</th><th>Overall</th></tr></thead><tbody>${rows.map(row=>`<tr><td><details><summary>${esc(row.case_id)} / ${Number(row.repeat)+1}</summary>${details(row)}</details></td>${['detection_correct','diagnosis_correct','actions_correct','procedures_correct'].map(key=>`<td>${outcome(row.checks?.[key])}</td>`).join('')}<td>${!row.expected.recovery_required && !row.executed ? 'Not applicable' : outcome(row.recovery ?? false)}</td><td>${outcome(row.task_success)}</td></tr>`).join('')}</tbody></table></div>`;
  }
  function showBatchCases(rows) {
    const size = 25;
    const renderPage = page => {
      const start = page * size;
      const end = Math.min(start + size, rows.length);
      const container = $g('batch-cases');
      container.innerHTML = `<div class="golden-history-row"><button class="secondary" type="button" id="golden-previous" ${page === 0 ? 'disabled' : ''}>Previous</button><span>Trials ${start + 1}–${end} of ${rows.length}</span><button class="secondary" type="button" id="golden-next" ${end === rows.length ? 'disabled' : ''}>Next</button></div>${casesTable(rows.slice(start,end))}`;
      $g('previous').onclick = () => renderPage(page - 1);
      $g('next').onclick = () => renderPage(page + 1);
    };
    $g('batch-cases').innerHTML = '';
    $g('batch-details').ontoggle = () => {
      if ($g('batch-details').open && !$g('batch-cases').hasChildNodes()) renderPage(0);
    };
    if ($g('batch-details').open) renderPage(0);
  }

  function renderStageProgress() {
    const progress = index.paired_comparison;
    const target = $g('stage-progress');
    if (!progress) { target.innerHTML = ''; return; }
    const states = {pending: 'Awaiting paid execution', running: 'Running', complete: 'Complete', blocked: 'Paid evaluation blocked'};
    const reason = progress.block_reason === 'credit_balance_exhausted' || progress.block_reason === 'insufficient_quota'
      ? 'OpenAI API credit exhausted' : progress.block_reason;
    const cell = value => `<td>${esc(value)}</td>`;
    const costAvailable = Object.values(progress.modes).some(result => result.estimated_cost_usd != null);
    const costHeader = costAvailable ? '<th>Estimated cost</th>' : '';
    const rows = Object.entries(progress.modes).map(([mode, result]) => {
      const matched = progress.matched_results[mode];
      const usage = `${result.token_usage.input_tokens.toLocaleString()} / ${result.token_usage.output_tokens.toLocaleString()}`;
      return `<tr>${cell(mode)}${cell(`${result.attempted} / ${result.planned}`)}${cell(result.errors)}${cell(result.attempted ? `${result.task_successes} / ${result.attempted}` : '—')}${cell(matched?.attempted ? `${matched.task_successes} / ${matched.attempted}` : '—')}${cell(usage)}${costAvailable ? cell(result.estimated_cost_usd == null ? '—' : '$' + result.estimated_cost_usd.toFixed(4)) : ''}</tr>`;
    }).join('');
    target.innerHTML = `<h3>Paired comparison · 100 cases</h3><p class="muted">500 new configurations across 400 Rules-only cases and 100 paired cases, plus 82 inherited cases. ${esc(states[progress.paid_status] || progress.paid_status)}${reason ? ' · ' + esc(reason) : ''}. ${progress.matched_attempts}/100 cases attempted by all three modes. Human label review pending.</p><div class="table-wrap"><table><thead><tr><th>Mode</th><th>Attempted / planned</th><th>Errors</th><th>Passed / attempted</th><th>Matched passes / attempts</th><th>Input / output tokens</th>${costHeader}</tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  function controls() {
    if (!catalog) return;
    const mode = $g('mode').value, caseInfo = catalog.cases.find(c=>c.case_id===$g('case').value);
    const available = catalog.modes.find(m=>m.id===mode)?.available;
    $g('run').disabled = refreshing || launching || !!activeId || !available || !caseInfo || $g('manifest').value!==catalog.manifest || (catalog.dataset_status==='draft' && !$g('draft').checked) || catalog.partition==='confirmation';
    $g('draft-gate').hidden = catalog.dataset_status!=='draft';
    $g('case').disabled = $g('mode').disabled = $g('manifest').disabled = launching || !!activeId || refreshing;
    $g('cost').textContent = mode==='rules' ? 'Rules uses no paid API calls.' : 'This click makes paid OpenAI API requests using the server configuration.';
    $g('reference').textContent = caseInfo ? `Reference: ${caseInfo.expected.diagnosis}; allowed plans ${JSON.stringify(caseInfo.expected.acceptable_action_plans)}; escalation ${caseInfo.expected.escalation_required ? 'required' : 'not required'}. Case review: ${caseInfo.review.status}.` : '';
    if (catalog.partition==='confirmation') $g('reference').textContent += ' Confirmation sets require full-set evaluation from the command line.';
  }
  async function aggregate() {
    renderStageProgress();
    const group = index.groups.find(g=>g.manifest_sha256===catalog.manifest_sha256 && g.mode===$g('mode').value);
    const latest = group?.latest_full_set;
    $g('context').textContent = `${catalog.name} · version ${catalog.version} · ${catalog.dataset_status.toUpperCase()} dataset · ${catalog.partition} · ${catalog.cases.length} reference cases · Labels ${catalog.label_status} · Human and semantic evidence review pending`;
    if (!latest) {
      reportKey = ''; $g('aggregate').innerHTML = '<p class="intro-note">Not evaluated: no completed full-set report for this manifest and mode. Single-case runs appear below.</p>';
      $g('batch-cases').innerHTML = ''; $g('batch-details').ontoggle = null; $g('class-metrics').innerHTML = ''; $g('batch-details').hidden = true; return;
    }
    const key = latest.report_file;
    if (key === reportKey) return;
    const report = await request(reportLink(key));
    // The mode may have changed while the report request was in flight.
    if (report.mode !== $g('mode').value || report.manifest_sha256 !== catalog.manifest_sha256) return;
    reportKey = key;
    const rows = report.cases, n = rows.length;
    const count = name=>rows.filter(r=>r.checks?.[name]===true).length;
    const recovery = rows.filter(r=>r.expected.recovery_required);
    $g('aggregate').innerHTML = `<p class="metadata">Full-set ${esc(report.mode)} · ${esc(time(report.created_utc))} · ${new Set(rows.map(r=>r.case_id)).size} cases · ${n} trials · ${rows.filter(r=>r.error_type).length} errors · <a href="${reportLink(key)}" target="_blank" rel="noopener">Saved JSON report</a></p><div class="golden-cards">${[
      metric('Complete task',rows.filter(r=>r.task_success).length,n,'All automated checks, including detector status.'),
      metric('Investigation',rows.filter(r=>r.investigation_success).length,n,'Correct response when investigation is invoked.'),
      metric('Diagnosis',count('diagnosis_correct'),n,'Expected primary diagnosis across all attempts.'),
      metric('Action plan',count('actions_correct'),n,'Matches an accepted reference action list.'),
      metric('Detector status',count('detection_correct'),n,'Expected anomaly or nominal status.'),
      metric('Procedure citations',count('procedures_correct'),n,'Required references were retrieved and cited.'),
      metric('Recovery',recovery.filter(r=>r.recovery===true).length,recovery.length,'Only trials requiring simulated recovery.')].join('')}</div><p class="muted">Errors remain in denominators. Repeats do not increase the independent case count. Automated checks do not complete human review of model claims.</p>`;
    showBatchCases(rows); $g('batch-details').hidden = false;
    const groups = Object.entries(report.by_class || {}).filter(([name])=>name!=='unclassified');
    $g('class-metrics').innerHTML = groups.length ? `<h3>Results by scenario class</h3><p class="muted">Focused selections reuse these same cases; they do not add independent observations.</p><div class="table-wrap"><table><thead><tr><th>Class</th><th>Cases / trials</th><th>Diagnosis</th><th>Investigation</th><th>Complete task</th></tr></thead><tbody>${groups.map(([name,s])=>`<tr><td>${esc(name.replaceAll('_',' '))}</td><td>${s.unique_cases} / ${s.trials}</td><td>${(100*s.check_pass_rates.diagnosis_correct).toFixed(1)}%</td><td>${(100*s.investigation_success_rate).toFixed(1)}%</td><td>${(100*s.task_success_rate).toFixed(1)}%</td></tr>`).join('')}</tbody></table></div>` : '';
  }
  function showReport(report) {
    $g('live-status').textContent = `${report.origin==='dashboard' ? 'Live' : 'Saved'} run · ${report.manifest} · ${report.dataset_status || 'draft'} dataset · labels ${report.label_status} · ${report.mode} · ${report.run_status} · ${time(report.created_utc)}${report.error_type ? ' · '+report.error_type : ''}`;
    $g('live-result').innerHTML = `<p><a href="${reportLink(report.report_file)}" target="_blank" rel="noopener">Open saved report</a></p>${report.cases.map(details).join('')}`;
  }
  async function poll() {
    if (!activeId || polling) return;
    polling = true;
    try {
      const report = await request(`/api/golden/evaluations/${encodeURIComponent(activeId)}`);
      showReport(report);
      if (report.run_status !== 'running') { activeId = null; controls(); await refresh(); }
    } catch (e) { error(e.message); if (e.status===404 || e.status===422) activeId=null; }
    finally { polling=false; controls(); }
  }
  async function refresh() {
    if (refreshing) return;
    refreshing = true;
    controls();
    try {
      const selectedManifest = $g('manifest').value;
      const query = selectedManifest ? '?manifest=' + encodeURIComponent(selectedManifest) : '';
      const [nextCatalog,nextIndex] = await Promise.all([request('/api/golden/cases'+query), request('/api/golden/reports'+query)]);
      const first = !catalog, oldHash = catalog?.manifest_sha256;
      catalog = nextCatalog; index = nextIndex;
      $g('manifest').innerHTML = catalog.manifests.map(m=>`<option value="${esc(m.id)}">${esc(m.name)}</option>`).join('');
      $g('manifest').value = catalog.manifest;
      const caseId = $g('case').value || 'golden-demo-001', mode = $g('mode').value || 'rules';
      $g('case').innerHTML = catalog.cases.map(c=>`<option value="${esc(c.case_id)}">${esc(c.case_id)}</option>`).join('');
      $g('case').value = catalog.cases.some(c=>c.case_id===caseId) ? caseId : catalog.cases[0]?.case_id;
      $g('mode').innerHTML = catalog.modes.map(m=>`<option value="${esc(m.id)}" ${m.available ? '' : 'disabled'}>${esc(m.id==='rules'?'Rules · no API cost':m.id==='rag'?'RAG · paid API':'Deep Agents · paid API')}${m.available?'':' · key missing'}</option>`).join('');
      $g('mode').value = catalog.modes.some(m=>m.id===mode && m.available) ? mode : 'rules';
      if (oldHash && oldHash!==catalog.manifest_sha256) { $g('draft').checked=false; reportKey=''; }
      $g('controls').hidden=false;
      $g('status').textContent = `Saved results refreshed ${new Date().toLocaleTimeString()}${index.skipped_reports ? ` · ${index.skipped_reports} unreadable reports skipped` : ''}.`;
      $g('history').innerHTML = index.history.length ? index.history.map(r=>`<div class="golden-history-row"><button class="secondary" type="button" data-golden-file="${esc(r.report_file)}">${esc(r.mode)} / ${esc(r.scope || (r.full_set?'full_set':'batch'))}</button><span>${esc(time(r.created_utc))} · ${esc(r.run_status)} · ${r.completed_trials}/${esc(r.planned_trials ?? '?')} trials${r.manifest_matches?'':' · DIFFERENT REFERENCE MANIFEST'}</span></div>`).join('') : '<p>No saved runs.</p>';
      $g('history').querySelectorAll('[data-golden-file]').forEach(button=>button.onclick=async()=>{try { const report=await request(reportLink(button.dataset.goldenFile)); showReport(report); } catch(e){error(e.message);} });
      if (index.active_id) activeId=index.active_id;
      controls(); await aggregate();
      if (first) {
        const savedId = activeId || remembered();
        if (savedId) {
          try { const saved=await request(`/api/golden/evaluations/${encodeURIComponent(savedId)}`); showReport(saved); if(saved.run_status==='running') activeId=savedId; }
          catch(e) { if(e.status!==404 && e.status!==422) error(e.message); }
        }
      }
      controls();
    } catch(e) { error(e.message); if(!catalog) $g('status').textContent='Golden evaluation requires the local Python server. Recorded explorers cannot launch evaluations.'; }
    finally { refreshing=false; controls(); }
  }
  $g('run').onclick = async () => {
    if ($g('run').disabled) return;
    launching=true; error(); controls();
    try {
      const job=await request('/api/golden/evaluations',{manifest:catalog.manifest,case_id:$g('case').value,mode:$g('mode').value,allow_draft:$g('draft').checked});
      activeId=job.evaluation_id; remember(activeId);
      $g('live-result').innerHTML=''; $g('live-status').textContent='Evaluation running…';
      await poll();
    } catch(e) { error(e.message); }
    finally { launching=false; controls(); }
  };
  $g('mode').onchange=()=>{ reportKey=''; controls(); aggregate().catch(e=>error(e.message)); };
  $g('manifest').onchange=()=>{ reportKey=''; $g('draft').checked=false; error(); refresh(); };
  $g('case').onchange=$g('draft').onchange=controls;
  $g('refresh').onclick=()=>{ error(); refresh(); };
  document.querySelector('[data-view="benchmarks"]')?.addEventListener('click',()=>refresh());
  setInterval(()=>{if(!document.hidden && !document.getElementById('benchmarks').hidden) refresh();},10000);
  setInterval(()=>{if(!document.hidden) poll();},2000);
  refresh();
})();
