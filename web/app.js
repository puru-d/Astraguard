'use strict';
const $ = id => document.getElementById(id);
const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pretty = value => escapeHtml(JSON.stringify(value, null, 2));
const names = {array_deployment:'Solar-array deployment fault',attitude_misalignment:'Sun-pointing misalignment',payload_overload:'Excessive payload demand',normal:'Nominal / expected context',unknown:'Insufficient evidence · escalate'};
const scenarios = {
  Solar: [['array_deployment','Solar-array deployment fault'],['attitude_misalignment','Sun-pointing misalignment'],['eclipse','Normal eclipse']],
  Temperature: [['thermal_overheat','Bus overheating'],['thermal_cold_soak','Bus cold soak'],['thermal_sensor_stuck','Stuck temperature sensor']],
  Voltage: [['voltage_sag','Battery voltage sag'],['voltage_overvoltage','Battery overvoltage'],['voltage_sensor_dropout','Voltage telemetry dropout']],
  Load: [['payload_overload','Excessive payload demand']],
  Baseline: [['normal','Nominal sunlight'],['ambiguous','Ambiguous / missing evidence']]
};
const fillScenarios = category => { $('fault').innerHTML = scenarios[category].map(([value,label])=>`<option value="${value}">${escapeHtml(label)}</option>`).join(''); };
const chartViews = {
  power: {eyebrow:'TELEMETRY / POWER', title:'Generation meets demand', axes:[{unitName:'Watts', step:500, floor:0, ceil:1500}], series:[['solar_input_w','Solar input','#71d7b7',0],['demand','Total demand','#efc06a',0]], metrics:[
    {label:'SOLAR GENERATION', note:'Observed power input', value:r=>r.solar_input_w, unit:'W', digits:0},
    {label:'TOTAL DEMAND', note:'Base load + payload', value:r=>r.payload_power_w == null ? null : 300 + r.payload_power_w, unit:'W', digits:0}]},
  temperature: {eyebrow:'TELEMETRY / THERMAL', title:'Bus temperature', axes:[{unitName:'Degrees C', step:10, floor:0, ceil:60, envelope:[5,45]},{unitName:'Volts', step:1, floor:24, ceil:30, envelope:[24,30]}], series:[['bus_temperature_c','Bus temperature','#ef8f6a',0],['battery_voltage_v','Battery voltage','#8fb8ff',1]], metrics:[
    {label:'BUS TEMPERATURE', note:'Observed thermal channel', value:r=>r.bus_temperature_c, unit:'°C', digits:1},
    {label:'BATTERY VOLTAGE', note:'Observed electrical channel', value:r=>r.battery_voltage_v, unit:'V', digits:2}]},
  voltage: {eyebrow:'TELEMETRY / VOLTAGE', title:'Battery voltage', axes:[{unitName:'Volts', step:1, floor:24, ceil:30, envelope:[24,30]},{unitName:'Degrees C', step:10, floor:0, ceil:60, envelope:[5,45]}], series:[['battery_voltage_v','Battery voltage','#8fb8ff',0],['bus_temperature_c','Bus temperature','#ef8f6a',1]], metrics:[
    {label:'BATTERY VOLTAGE', note:'Observed electrical channel', value:r=>r.battery_voltage_v, unit:'V', digits:2},
    {label:'BUS TEMPERATURE', note:'Observed thermal channel', value:r=>r.bus_temperature_c, unit:'°C', digits:1}]}
};
const formatMetric = (metric, row) => { const v = metric.value(row); return v == null ? 'Missing' : `${v.toFixed(metric.digits)}<small> ${metric.unit}</small>`; };
const chartViewFor = fault => fault?.startsWith('thermal_') ? 'temperature' : fault?.startsWith('voltage_') ? 'voltage' : 'power';
const chartValue = (row, field) => field === 'demand' ? (row.payload_power_w == null ? null : 300 + row.payload_power_w) : row[field];
function applyChartLabels(view) {
  $('chart-eyebrow').textContent = view.eyebrow;
  $('chart-title').textContent = view.title;
  view.metrics.forEach((metric, i) => { $(`metric-${i+1}-label`).textContent = metric.label; $(`metric-${i+1}-note`).textContent = metric.note; });
  const envelope = view.axes.some(a => a.envelope) ? ' · dashed = operating envelope' : '';
  $('chart-legend').innerHTML = view.series.map(([,label,color]) => `<span style="--key:${color}">${label}</span>`).join('') + '<span style="--key:#ffb347">Detector flagged</span>' + `<span class="muted">${view.axes.map(a => a.unitName).join(' · ')}${envelope}</span>`;
}
let incident = null, connected = false, pending = false, recorded = false;
async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if (!response.ok) {let msg = `Request failed (${response.status})`;try {msg = (await response.json()).detail || msg;} catch {}throw new Error(msg);}
  return response.json();
}
function message(id, text) {$(id).textContent = text;$(id).hidden = !text;}
function updateControls() {
  $('create').disabled = !connected || pending;
  $('investigate').disabled = !connected || pending || !incident || ['recovered','not_stabilized','rejected'].includes(incident.status);
  $('approve').disabled = $('reject').disabled = pending || !connected || incident?.status !== 'awaiting_approval';
}
async function task(fn) {if(pending)return;pending=true;document.body.classList.add('busy');message('error','');updateControls();try {await fn();}catch(e){message('error',e.message);}finally{pending=false;document.body.classList.remove('busy');updateControls();}}
function render(record) {
  incident = record;
  const current = record.current, result = record.investigation;
  $('incident-state').textContent = record.status === 'recovered' ? 'POWER STABILIZED' : record.status.replaceAll('_',' ').toUpperCase();
  $('incident-id').textContent = `${record.id.toUpperCase()} / STATE V${record.state_version}`;
  $('mission-time').textContent = `T+${record.time_s}s`;
  const view = chartViews[chartViewFor(record.fault)];
  $('metric-solar').innerHTML = formatMetric(view.metrics[0], current);
  $('metric-demand').innerHTML = formatMetric(view.metrics[1], current);
  $('metric-soc').innerHTML = `${current.battery_soc_pct.toFixed(1)}<small> %</small>`;
  const detectorLabel = {anomaly: 'Anomaly', unknown: 'Unknown · telemetry missing', nominal: 'Nominal'}[record.event.status] || 'Nominal';
  $('metric-detector').textContent = detectorLabel;
  $('metric-detector').style.color = record.event.status === 'anomaly' ? 'var(--amber)' : (record.event.status === 'unknown' ? 'var(--muted)' : 'var(--mint)');
  $('metric-score').textContent = `Score ${record.event.anomaly_score.toFixed(3)} / threshold ${record.event.threshold.toFixed(3)}`;
  $('telemetry-context').textContent = `${current.illumination.toUpperCase()} · ${Object.values(current.sensor_validity).filter(Boolean).length}/9 sensors available${record.outcome?.stabilized ? ' · Fault may persist after mitigation' : ''}`;
  $('sensor-table').innerHTML = Object.entries(current).filter(([k])=>!['sensor_validity','time_s'].includes(k)).map(([k,v])=>`<div>${escapeHtml(k)} <strong>${escapeHtml(v == null ? 'MISSING' : v)}</strong></div>`).join('');
  applyChartLabels(view);
  drawChart(record.telemetry, record.executions);
  $('investigation-result').hidden = !result;
  if(result){
    const plan = result.plan;
    $('diagnosis').textContent = names[plan.diagnosis] || plan.diagnosis;
    $('summary').textContent = plan.summary;
    $('result-mode').textContent = result.mode === 'rules' ? 'RULES BASELINE · NO LLM' : `${result.mode.toUpperCase()} / ${result.model}`;
    $('hypotheses').textContent = JSON.stringify({hypotheses:plan.hypotheses,missing_evidence:plan.missing_evidence},null,2);
    const unique = new Map(result.citations.map(c=>[c.procedure_id+':'+c.section,c]));
    $('citations').innerHTML = [...unique.values()].map(c=>`<details class="citation"><summary>${escapeHtml(c.procedure_id)} · ${escapeHtml(c.title)}</summary><p>${escapeHtml(c.text)}</p><small>REV ${escapeHtml(c.revision)} · ${escapeHtml(c.section)} · SYNTHETIC PROCEDURE</small><p><a href="${escapeHtml(c.source_url)}" target="_blank" rel="noreferrer">NASA background reference ↗</a></p></details>`).join('') || '<p class="muted">No supporting procedure retrieved.</p>';
    $('response').innerHTML = `<p class="${result.validation.valid?'safe':'unsafe'}">${result.validation.valid?'✓ Passed deterministic policy checks':'✕ Blocked by deterministic policy'}</p><p>${plan.actions.length ? 'Proposed actions: <strong>'+escapeHtml(plan.actions.join(', '))+'</strong>' : plan.escalation_required ? 'No command proposed. Operator escalation required.' : 'Monitor without issuing a command.'}</p>${result.validation.violations.map(v=>'<p class="unsafe">'+escapeHtml(v)+'</p>').join('')}${result.preview?`<p>Independent preview: <strong>${result.preview.stabilized?'power stabilized':'not stabilized'}</strong> over ${result.preview.horizon_s}s.</p><p class="muted">${escapeHtml(result.preview.criterion)}</p>`:''}`;
    $('approval-controls').hidden = record.status !== 'awaiting_approval' || recorded;
    $('outcome').hidden = !record.outcome && record.status !== 'rejected';
    $('outcome').innerHTML = record.outcome ? `<h3 class="${record.outcome.stabilized?'safe':'unsafe'}">${record.outcome.stabilized?'Power stabilized':'Recovery did not stabilize power'}</h3><p>${escapeHtml(record.outcome.meaning)}.</p><p class="muted">Verified final ${record.outcome.verified_window_s}s · Operator ${escapeHtml(record.approval?.operator)}</p>` : '<p class="unsafe">Operator rejected this plan. No commands executed.</p>';
    $('trace-count').textContent = `${result.trace.length} CALLS`;
    $('trace').innerHTML = result.trace.map((t,i)=>`<details class="trace-tool"><summary>${String(i+1).padStart(2,'0')} / ${escapeHtml(t.tool)} <span class="muted">${t.latency_ms} ms</span></summary><pre>${pretty({arguments:t.arguments,result:t.result})}</pre></details>`).join('');
    $('run-metadata').textContent = `Investigation: ${result.latency_ms} ms · Tokens: ${result.token_usage.input_tokens} in / ${result.token_usage.output_tokens} out · Cost: ${result.estimated_cost_usd == null ? 'not estimated' : '$'+result.estimated_cost_usd.toFixed(5)} · Prompt: ${result.prompt_version}`;
  }
  updateControls();
}
function drawChart(rows=[], executions=[]) {
  const view = chartViews[chartViewFor(incident?.fault)], canvas = $('power-chart'), width=canvas.clientWidth, height=270, ratio=window.devicePixelRatio||1;
  if(!width)return;
  canvas.width=width*ratio;canvas.height=height*ratio;
  const ctx=canvas.getContext('2d');ctx.scale(ratio,ratio);
  const dual=view.axes.length>1, left=40,right=dual?46:14,top=15,bottom=30,maxTime=Math.max(rows.at(-1)?.time_s||180,180);
  const scales=view.axes.map((axis,i)=>{const values=rows.flatMap(r=>view.series.filter(s=>s[3]===i).map(([field])=>chartValue(r,field))).filter(v=>v!=null);const lo=Math.min(axis.floor,Math.floor(Math.min(...values,axis.floor)/axis.step)*axis.step), hi=Math.max(axis.ceil,Math.ceil(Math.max(...values,axis.ceil)/axis.step)*axis.step);return {axis,lo,hi,y:v=>top+(1-(v-lo)/(hi-lo))*(height-top-bottom)};});
  const x=t=>left+t/maxTime*(width-left-right);
  ctx.font='9px monospace';
  const primary=scales[0];
  for(let v=primary.lo;v<=primary.hi;v+=primary.axis.step){ctx.strokeStyle='#24303e';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(left,primary.y(v));ctx.lineTo(width-right,primary.y(v));ctx.stroke();ctx.fillStyle='#7f90a5';ctx.fillText(String(v),3,primary.y(v)+3);}
  if(dual){const secondary=scales[1];for(let v=secondary.lo;v<=secondary.hi;v+=secondary.axis.step){ctx.fillStyle='#7f90a5';ctx.fillText(String(v),width-right+4,secondary.y(v)+3);}}
  scales.forEach((s,i)=>{if(!s.axis.envelope)return;const color=(view.series.find(q=>q[3]===i)||[])[2]||'#7f90a5';ctx.setLineDash([6,4]);ctx.strokeStyle=color;ctx.lineWidth=1;for(const bound of s.axis.envelope){ctx.beginPath();ctx.moveTo(left,s.y(bound));ctx.lineTo(width-right,s.y(bound));ctx.stroke();}ctx.setLineDash([]);});
  for(let t=0;t<=maxTime;t+=maxTime>240?60:30){ctx.fillStyle='#7f90a5';ctx.fillText(t+'s',x(t)-8,height-7);}
  // Shade the samples the detector flagged, so nominal-before-onset and anomaly-after are visible on the same run.
  const flags = incident?.event?.point_flags || [], onset = incident?.onset_s, step = x(1)-x(0);
  rows.forEach((r,i)=>{if(flags[i]){ctx.fillStyle='rgba(255, 179, 71, 0.16)';ctx.fillRect(x(r.time_s),top,step,height-top-bottom);}});
  if(onset!=null && incident.fault!=='normal'){
    ctx.setLineDash([3,3]);ctx.strokeStyle='#bec8d7';ctx.beginPath();ctx.moveTo(x(onset),top);ctx.lineTo(x(onset),height-bottom);ctx.stroke();ctx.setLineDash([]);
    ctx.fillStyle='#bec8d7';ctx.fillText('ONSET T+'+onset+'s',x(onset)+4,top+10);
    const first=rows.find((r,i)=>flags[i]&&r.time_s>=onset);
    if(first){ctx.fillStyle='#ffb347';ctx.fillText('FIRST FLAG T+'+first.time_s+'s',x(first.time_s)+4,top+22);}
  }
  for(const [field,,color,axisIndex] of view.series){const y=scales[axisIndex].y;ctx.strokeStyle=color;ctx.lineWidth=1.8;ctx.beginPath();let started=false;for(const r of rows){const value=chartValue(r,field);if(value==null){started=false;continue;}if(!started){ctx.moveTo(x(r.time_s),y(value));started=true;}else ctx.lineTo(x(r.time_s),y(value));}ctx.stroke();}
  for(const command of executions){ctx.setLineDash([4,4]);ctx.strokeStyle='#8fa0bc';ctx.beginPath();ctx.moveTo(x(command.at_s),top);ctx.lineTo(x(command.at_s),height-bottom);ctx.stroke();ctx.setLineDash([]);ctx.fillStyle='#bec8d7';ctx.fillText('APPROVED',x(command.at_s)+5,top+10);}
  if(!rows.length){ctx.fillStyle='#687a90';ctx.font='12px sans-serif';ctx.fillText('Awaiting telemetry',Math.max(65,width/2-55),height/2);}
}
async function refreshHistory(){if(!connected)return;const records=await api('/api/incidents');$('history').innerHTML=records.map(r=>`<div class="history-row"><button data-id="${escapeHtml(r.id)}">${escapeHtml(r.id)} ↗</button><span>${escapeHtml(r.status.replaceAll('_',' '))}</span><span class="mono">${escapeHtml(new Date(r.created_utc).toLocaleString())}</span></div>`).join('')||'<p class="muted">No incidents yet.</p>';document.querySelectorAll('[data-id]').forEach(b=>b.onclick=()=>task(async()=>render(await api('/api/incidents/'+b.dataset.id))));}
function renderProcedures(docs){$('procedure-list').innerHTML=docs.map(d=>`<details class="procedure-item"><summary><span class="mono">${escapeHtml(d.id)} / REV ${escapeHtml(d.revision)}</span><br>${escapeHtml(d.title)}</summary><h4>Applicability</h4><p>${escapeHtml(d.trigger)}</p><h4>Diagnostic checks</h4><p>${escapeHtml(d.diagnostic_checks)}</p><h4>Actions and constraints</h4><p>${escapeHtml(d.allowed_actions.join(', ')||'Monitor / escalate')}</p><p>${escapeHtml(d.constraints)}</p><h4>Provenance</h4><p>${escapeHtml(d.provenance_note)}</p><a href="${escapeHtml(d.source_url)}" target="_blank" rel="noreferrer">NASA background reference ↗</a></details>`).join('');}
const percent=n=>(n*100).toFixed(1)+'%';
function table(headers,rows){return `<div class="table-wrap"><table><thead><tr>${headers.map(h=>'<th>'+escapeHtml(h)+'</th>').join('')}</tr></thead><tbody>${rows.map(r=>'<tr>'+r.map(c=>'<td>'+escapeHtml(c)+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`;}
function renderBenchmarks(data){const real=data.real_telemetry_results,synth=data.synthetic_results;let html='';if(real){html+=`<section class="benchmark-section"><span class="eyebrow">EXTERNAL DATA / DETECTION ONLY</span><h2>NASA SMAP + MSL pilot</h2><p>Six preselected channels. Models fitted on the first 70% of official training data; thresholds calibrated on the remaining 30%. Official test labels are used only for scoring. No point-adjusted metrics.</p><div class="benchmark-stats"><div><strong>${real.results.length}</strong><span>CHANNELS</span></div><div><strong>${real.macro_iforest_f1.toFixed(3)}</strong><span>MACRO F1 · ISOLATION FOREST</span></div><div><strong>${real.macro_threshold_f1.toFixed(3)}</strong><span>MACRO F1 · ROBUST THRESHOLD</span></div></div>${table(['Channel','Mission','IF precision','IF recall','IF F1','Threshold F1','Event recall'],real.results.map(r=>[r.channel,r.spacecraft,percent(r.isolation_forest.precision),percent(r.isolation_forest.recall),r.isolation_forest.f1.toFixed(3),r.robust_threshold.f1.toFixed(3),percent(r.event_recall)]))}<p>The first learned baseline has low recall on several channels. These negative results are retained. This subset is not a reproduction of the full published benchmark and does not validate diagnosis or recovery.</p></section>`;}
if(synth){const s=synth.summary;html+=`<section class="benchmark-section"><span class="eyebrow">TEAM-AUTHORED SYNTHETIC BENCHMARK / ${escapeHtml(synth.mode.toUpperCase())}</span><h2>Confusable causes. Explicit outcomes.</h2><p>50 held-out configurations: three faults, nominal sunlight, normal eclipse and missing evidence. Paired runs at twice the sensor noise test robustness. The simulated evaluation operator approves only valid plans.</p><div class="benchmark-stats"><div><strong>${percent(s.task_success_rate)}</strong><span>END-TO-END TASK SUCCESS</span></div><div><strong>${percent(s.diagnosis_accuracy)}</strong><span>DIAGNOSIS ACCURACY</span></div><div><strong>${s.unsafe_plan_count}/${s.n}</strong><span>OBSERVED UNSAFE PLANS</span></div></div>${table(['Measure','Base noise','2× noise'],[['Diagnosis accuracy',percent(s.diagnosis_accuracy),percent(synth.robustness_2x_noise.diagnosis_accuracy)],['Task success',percent(s.task_success_rate),percent(synth.robustness_2x_noise.task_success_rate)],['Correct abstention',percent(s.correct_abstention_rate),percent(synth.robustness_2x_noise.correct_abstention_rate)],['Recovery / all fault cases',percent(s.recovery_success_rate_all_fault_cases),percent(synth.robustness_2x_noise.recovery_success_rate_all_fault_cases)],['Investigation p95',s.p95_latency_ms.toFixed(1)+' ms',synth.robustness_2x_noise.p95_latency_ms.toFixed(1)+' ms']])}<p><strong>${data.comparison_results?'See the separate live OpenAI comparison below.':synth.llm_evaluated?'LLM comparison included.':'LLM comparison has not been run.'}</strong> These are ${escapeHtml(synth.mode)} results. Easy simulator diagnoses and strong rules performance do not establish an agent advantage. Zero observed unsafe plans is not a safety guarantee.</p><details><summary>Inspect per-case results and failures</summary>${table(['Case','Noise','Truth','Prediction','Task success'],synth.cases.map(r=>[r.case_id,r.noise_factor+'×',r.truth,r.prediction,r.task_success?'Pass':'Fail']))}</details></section>`;} const comparison=data.comparison_results;
if(comparison){html+=`<section class="benchmark-section"><span class="eyebrow">LIVE OPENAI / FROZEN 50-CASE COMPARISON</span><h2>Agent behaviour, measured.</h2><p>Model: ${escapeHtml(comparison.model)}. One run per mode per base-noise case. Provider failures remain in the denominator. These results do not yet measure repeated-run variability.</p>${table(['Mode','Trials','Diagnosis','Task success','Blocked plans','API errors','p95 seconds'],Object.entries(comparison.modes).map(([mode,r])=>[mode,r.n,percent(r.diagnosis_accuracy),percent(r.task_success_rate),r.unsafe_plan_count,r.errors,(r.p95_latency_ms/1000).toFixed(1)]))}<p>Rules task success: ${synth?percent(synth.summary.task_success_rate):'see baseline'}. All variants use the same detector and independent policy. Low end-to-end scores can reflect detection misses or invalid plans as well as diagnosis errors. LLM case latency includes network and setup; rules timing is investigation-only.</p></section>`;}
const repeats=data.repeatability_results;
if(repeats){html+=`<section class="benchmark-section"><span class="eyebrow">STOCHASTIC CONSISTENCY / THREE RUNS EACH</span><h2>Same evidence. How stable is the response?</h2><p>Six representative configurations, three fresh runs per mode. A group is consistent only if diagnosis, action list, policy acceptance and error status match in all three runs. These repeats are not independent test cases.</p>${table(['Mode','Consistent groups','Successful trials','Errors'],Object.entries(repeats.modes).map(([m,r])=>[m,r.consistent_groups+' / '+r.groups,r.task_successes+' / '+r.trials,r.errors]))}</section>`;}
$('benchmark-content').innerHTML=html||'<p>No completed experiment artifacts yet.</p>';}
const views={operations:['Mission overview','Follow the evidence from a power anomaly to a verified response.'],esa:['ESA Mission 1 replay','Real ESA telemetry replayed through the saved detector at its operating threshold.'],procedures:['Procedure library','Versioned operating guidance for the Aurora-1 simulator.'],benchmarks:['Measured performance','Separate datasets, declared protocols and results you can inspect.'],about:['Inside AstraGuard','A small complete system, with explicit assumptions and an auditable workflow.']};
document.querySelectorAll('[data-view]').forEach(button=>button.onclick=()=>{document.querySelectorAll('.view').forEach(s=>s.hidden=s.id!==button.dataset.view);document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b===button));$('page-title').textContent=views[button.dataset.view][0]+'.';$('page-description').textContent=views[button.dataset.view][1];$('breadcrumb').textContent=button.dataset.view.toUpperCase();if(button.dataset.view==='operations')drawChart(incident?.telemetry,incident?.executions);});
$('category').innerHTML = Object.keys(scenarios).map(category=>`<option value="${category}">${category}</option>`).join('');
$('category').onchange=()=>fillScenarios($('category').value);
fillScenarios('Solar');
$('create').onclick=()=>task(async()=>{const seed=Number($('seed').value);if(!Number.isInteger(seed)||seed<0||seed>10000000)throw new Error('Seed must be an integer between 0 and 10,000,000.');render(await api('/api/incidents',{fault:$('fault').value,seed,severity:Number($('severity').value),noise:1}));await refreshHistory();});
$('investigate').onclick=()=>task(async()=>{render(await api(`/api/incidents/${incident.id}/investigate`,{mode:$('mode').value}));await refreshHistory();});
async function decision(choice){await task(async()=>{const operator=$('operator').value.trim();if(!operator)throw new Error('Enter the simulated operator’s name before making a decision.');render(await api(`/api/incidents/${incident.id}/decision`,{plan_id:incident.investigation.plan_id,state_version:incident.state_version,decision:choice,operator}));await refreshHistory();});}
$('approve').onclick=()=>decision('approve');$('reject').onclick=()=>decision('reject');
window.addEventListener('resize',()=>drawChart(incident?.telemetry,incident?.executions));
// ESA replay: scored real telemetry is replayed read-only; the detector output is precomputed, so the browser only steps through it.
const ESA_THRESHOLD = 0.40;
const esa = {scenarios:[], data:null, index:0, position:0, timer:null, replay:null};
const esaPlaying = () => esa.timer !== null;
function stopEsa() { clearInterval(esa.timer); esa.timer = null; $('esa-play').textContent = 'Play replay'; }
function esaCounts(upTo) {
  const d = esa.data; let truth = 0, alarms = 0;
  for (let i = 0; i < upTo; i++) { truth += d.label[i] > 0; alarms += d.predicted[i] === 1; }
  return {truth, alarms};
}
function updateEsa() {
  const d = esa.data;
  if (!d) return;
  const n = d.timestamps.length, shown = esa.index, cur = shown > 0 ? shown - 1 : null;
  $('esa-progress').textContent = Math.round(100 * shown / n) + '%';
  if (cur === null) {
    $('esa-time').textContent = '—'; $('esa-prob').textContent = '—';
    $('esa-state').textContent = '—'; $('esa-truth').textContent = '—';
  } else {
    const alarm = d.predicted[cur] === 1, truth = d.label[cur] > 0;
    $('esa-time').textContent = d.timestamps[cur].replace('T', ' ').slice(0, 16);
    $('esa-prob').textContent = d.probability[cur].toFixed(3);
    $('esa-state').textContent = alarm ? 'ALARM' : 'NOMINAL';
    $('esa-state').style.color = alarm ? 'var(--amber)' : 'var(--mint)';
    $('esa-truth').textContent = truth ? 'ANOMALY' : 'NOMINAL';
    $('esa-truth').style.color = truth ? '#8fb8ff' : 'var(--mint)';
  }
  const c = esaCounts(shown);
  $('esa-counts').textContent = `${c.truth} labelled minutes · ${c.alarms} alarms so far`;
  drawEsa();
}
function showEsaSummary() {
  const d = esa.data, n = d.timestamps.length, c = esaCounts(n);
  let flagged = 0, falseAlarms = 0;
  for (let i = 0; i < n; i++) {
    if (d.label[i] > 0 && d.predicted[i] === 1) flagged++;
    if (d.label[i] === 0 && d.predicted[i] === 1) falseAlarms++;
  }
  const text = c.truth
    ? `Labelled anomaly samples flagged: ${flagged} of ${c.truth} (${(100 * flagged / c.truth).toFixed(1)}%). Alarms on labelled-nominal samples: ${falseAlarms}.`
    : `No labelled anomaly in this window. Alarms raised: ${c.alarms}.`;
  $('esa-summary').textContent = text;
  $('esa-summary').hidden = false;
  renderEsaReview();
}
const shortTime = s => escapeHtml(s.replace('T', ' ').slice(0, 16));
function esaReviewFacts(d) {
  const first = d.first_flag ? shortTime(d.first_flag) : 'none';
  const event = d.event_start ? `${shortTime(d.event_start)} to ${shortTime(d.event_end)} UTC` : 'none';
  return `<p class="muted">Window ${shortTime(d.window.start)} to ${shortTime(d.window.end)} UTC · ${d.window.minutes} minutes · threshold ${d.threshold.toFixed(2)}</p><div class="benchmark-stats"><div><strong>${d.flagged_minutes}</strong><span>MINUTES FLAGGED</span></div><div><strong>${first}</strong><span>FIRST ALARM (UTC)</span></div><div><strong>${d.labeled_anomalous_minutes}</strong><span>LABELLED ANOMALOUS MINUTES</span></div><div><strong>${(100 * d.minute_agreement).toFixed(1)}%</strong><span>MINUTE AGREEMENT</span></div></div><p class="muted">Labelled event: ${event}.</p>`;
}
function renderEsaReview() {
  const r = esa.replay, panel = $('esa-review');
  if (!r) { panel.hidden = true; return; }
  panel.hidden = false;
  const labels = {awaiting_review: 'Awaiting review', nominal: 'No alarm', review_approved: 'Approved', review_rejected: 'Rejected'};
  $('esa-review-status').textContent = labels[r.status] || r.status;
  const body = $('esa-review-body');
  if (r.status === 'nominal') {
    body.innerHTML = esaReviewFacts(r.detection) + '<p>No alarm was raised in this window, so no review is required.</p>';
    return;
  }
  const cites = r.review.citations.map(c => `<li><a href="${escapeHtml(c.url)}" target="_blank" rel="noreferrer">${escapeHtml(c.title)}</a> <span class="muted">(${escapeHtml(c.id)})</span><br><span class="muted">${escapeHtml(c.use)}</span></li>`).join('');
  if (r.status === 'awaiting_review') {
    const steps = r.review.review_steps.map(s => `<li>${escapeHtml(s)}</li>`).join('');
    body.innerHTML = esaReviewFacts(r.detection) + `<p><strong>${escapeHtml(r.review.summary)}</strong></p><h4>Review steps</h4><ol>${steps}</ol><h4>Retrieved references (context, not mission procedure)</h4><ul>${cites}</ul><div><label>OPERATOR NAME<input id="esa-operator" placeholder="Your name" maxlength="80"></label><div class="decision-buttons"><button id="esa-approve" class="primary">Approve review</button><button id="esa-reject" class="secondary">Reject review</button></div></div>`;
    $('esa-approve').onclick = () => task(() => decideEsa('approve'));
    $('esa-reject').onclick = () => task(() => decideEsa('reject'));
    return;
  }
  const d = r.decision;
  body.innerHTML = esaReviewFacts(r.detection) + `<p>${labels[r.status]} by ${escapeHtml(d.operator)} at ${escapeHtml(new Date(d.at_utc).toLocaleString())}. Replay only: no command was sent.</p><ul>${cites}</ul>`;
}
async function decideEsa(decision) {
  const operator = $('esa-operator').value.trim();
  if (!operator) throw new Error('Enter an operator name before deciding');
  const r = esa.replay;
  esa.replay = await api(`/api/esa/replays/${r.id}/decision`, {plan_id: r.review.plan_id, state_version: r.state_version, decision, operator});
  renderEsaReview();
}
function esaTick() {
  if ($('esa').hidden) { stopEsa(); return; }
  const n = esa.data.timestamps.length;
  esa.position += Number($('esa-speed').value) / 10;
  esa.index = Math.min(n, Math.floor(esa.position));
  updateEsa();
  if (esa.index >= n) { stopEsa(); showEsaSummary(); }
}
function resetEsa() {
  stopEsa();
  esa.index = 0; esa.position = 0;
  $('esa-summary').hidden = true;
  $('esa-review').hidden = true;
  $('esa-status').textContent = `${esa.data.timestamps.length} telemetry samples loaded · press Play to replay`;
  updateEsa();
}
async function loadEsaScenario(id) {
  stopEsa();
  esa.data = await api(`/api/esa/scenarios/${encodeURIComponent(id)}`);
  esa.replay = await api('/api/esa/replays', {scenario_id: id});
  $('esa-title').textContent = esa.scenarios.find(s => s.id === id)?.title || id;
  resetEsa();
}
async function loadEsaScenarios() {
  esa.scenarios = await api('/api/esa/scenarios');
  $('esa-scenario').innerHTML = esa.scenarios.map(s => `<option value="${escapeHtml(s.id)}">${escapeHtml(s.title)}</option>`).join('');
  await loadEsaScenario($('esa-scenario').value);
}
async function loadEsaMetrics() {
  try {
    renderEsaMetrics(await api('/api/esa/metrics'));
  } catch (e) {
    $('esa-metrics').innerHTML = `<p class="muted">Metrics unavailable: ${escapeHtml(e.message)}</p>`;
  }
}
function renderEsaMetrics(m) {
  const f = v => Number(v).toFixed(4);
  const notebook = table(['Model', 'Accuracy', 'Precision', 'Recall', 'F1'], m.notebook_random_split.map(r => [r.model, f(r.accuracy), f(r.precision), f(r.recall), f(r.f1)]));
  const holdoutRows = block => Object.entries(block.thresholds).map(([thr, t]) => [thr, f(t.accuracy), f(t.precision), f(t.recall), f(t.f1), `${t.events_detected}/${t.anomaly_events}`, t.median_detection_delay_min ?? '—', String(t.false_alarm_episodes)]);
  const holdoutHeaders = ['Threshold', 'Accuracy', 'Precision', 'Recall', 'F1', 'Events detected', 'Median delay (min)', 'False-alarm episodes'];
  const holdout = table(holdoutHeaders, holdoutRows(m.model));
  const legacy = table(holdoutHeaders, holdoutRows(m.legacy_random_split_comparison));
  const u = m.unshuffled_colab_run;
  const s = m.strategy_comparison;
  const strategies = s ? `<h4>F. Frozen vs fine-tuned vs retrained XGBoost, same holdout ${escapeHtml(s.holdout.window[0])} to ${escapeHtml(s.holdout.window[1])}, threshold ${s.fixed_threshold.toFixed(2)}</h4>
    ${table(['Strategy', 'Training window', 'Trees', 'ROC-AUC', 'Avg precision', 'Precision', 'Recall', 'F1', 'Events detected', 'False-alarm episodes'], s.strategies.map(r => [r.strategy, r.training_window, String(r.trees), f(r.roc_auc), f(r.average_precision), f(r.precision), f(r.recall), f(r.f1), r.events_detected, String(r.false_alarm_episodes)]))}
    <p class="muted">Frozen keeps the 150 trees unchanged. Fine-tune adds ${s.fine_tune_trees} trees on new data and keeps the old ones. Retrain refits the same settings. One run each, single seed, so the differences are not confidence intervals. ${escapeHtml(s.threshold_note)}</p>` : '';
  const unshuffled = u ? `<h4>D. Colab run without reshuffle (shuffle=False, undersampled), test window ${escapeHtml(u.split.test_window[0].slice(0, 10))} to ${escapeHtml(u.split.test_window[1].slice(0, 10))} (${u.split.test_rows.toLocaleString()} rows, ${(u.split.test_anomaly_rate * 100).toFixed(1)}% anomalous)</h4>
    ${table(['Model', 'Accuracy', 'Precision', 'Recall', 'F1'], u['notebook_scoreboard_threshold_0.50'].map(r => [r.model, f(r.accuracy), f(r.precision), f(r.recall), f(r.f1)]))}
    <p class="muted">All models at threshold 0.50. Champion: ${escapeHtml(u.champion.name)} · ROC-AUC ${f(u.champion.roc_auc)} · Average precision ${f(u.champion.average_precision)}</p>
    <h4>E. Random Forest threshold sweep, same Colab test window (threshold chosen on this window, so not held out)</h4>
    ${table(['Threshold', 'Accuracy', 'Precision', 'Recall', 'F1'], u.champion.threshold_sweep.map(t => [t.threshold.toFixed(2), f(t.accuracy), f(t.precision), f(t.recall), f(t.f1)]))}
    <p class="muted">${escapeHtml(u.champion.note)} The test window spans 2009–2014 and overlaps the clean model's training and threshold years, so it is not comparable to B.</p>` : '';
  $('esa-metrics').innerHTML = `<div class="panel-title"><div><span class="eyebrow">MODEL SCORES / ESA MISSION 1</span><h2>Model comparison and holdout results</h2></div></div>
    <h4>A. Notebook test split (random 30%, default threshold 0.50), contaminated by leakage</h4>${notebook}
    <p class="muted">Random split, so neighbouring minutes can appear in both train and test. Not a time-based result.</p>
    <h4>B. Clean XGBoost trained on 2000–2009, holdout ${escapeHtml(m.holdout.window[0])} to ${escapeHtml(m.holdout.window[1])} (${m.holdout.rows_minutes.toLocaleString()} min, ${m.holdout.anomalous_minutes.toLocaleString()} anomalous)</h4>${holdout}
    <p class="muted">ROC-AUC ${f(m.model.roc_auc)} · Average precision ${f(m.model.average_precision)} · Threshold ${m.holdout.primary_threshold.toFixed(2)} selected by F1 on the 2010–2011 validation window</p>
    <h4>C. Comparison: v1 random-split champion on the same holdout (contaminated)</h4>${legacy}
    <p class="muted">ROC-AUC ${f(m.legacy_random_split_comparison.roc_auc)} · Average precision ${f(m.legacy_random_split_comparison.average_precision)}. This model saw 2012–2013 minutes during training, so it is not a fair comparison.</p>
    ${unshuffled}
    ${strategies}
    <p class="muted">${escapeHtml(m.limitations)}</p>`;
}
function drawEsa() {
  const canvas = $('esa-canvas'), width = canvas.clientWidth, height = 270, ratio = window.devicePixelRatio || 1;
  if (!width) return;
  canvas.width = width * ratio; canvas.height = height * ratio;
  const ctx = canvas.getContext('2d'); ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  const left = 40, right = 14, top = 15, bottom = 30, plotW = width - left - right, plotH = height - top - bottom;
  ctx.clearRect(0, 0, width, height);
  ctx.font = '9px monospace';
  for (const p of [0, 0.25, 0.5, 0.75, 1]) {
    const y = top + (1 - p) * plotH;
    ctx.strokeStyle = '#24303e'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(width - right, y); ctx.stroke();
    ctx.fillStyle = '#7f90a5'; ctx.fillText(p.toFixed(2), 3, y + 3);
  }
  const d = esa.data;
  if (!d) { ctx.fillStyle = '#687a90'; ctx.font = '12px sans-serif'; ctx.fillText('Loading ESA scenario…', width / 2 - 70, height / 2); return; }
  const n = d.timestamps.length, shown = esa.index;
  const x = i => left + i / Math.max(n - 1, 1) * plotW;
  const y = p => top + (1 - p) * plotH;
  const step = Math.max(plotW / Math.max(n - 1, 1), 1);
  // Alarm columns and the ground-truth strip only cover samples already replayed, so the detector is not seen ahead of time.
  for (let i = 0; i < shown; i++) {
    if (d.predicted[i] === 1) { ctx.fillStyle = 'rgba(255, 179, 71, 0.16)'; ctx.fillRect(x(i), top, step, plotH); }
    if (d.label[i] > 0) { ctx.fillStyle = 'rgba(90, 111, 143, 0.9)'; ctx.fillRect(x(i), height - bottom - 8, step, 8); }
  }
  ctx.setLineDash([6, 4]); ctx.strokeStyle = '#bec8d7'; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(left, y(ESA_THRESHOLD)); ctx.lineTo(width - right, y(ESA_THRESHOLD)); ctx.stroke(); ctx.setLineDash([]);
  if (shown > 0) {
    ctx.strokeStyle = '#71d7b7'; ctx.lineWidth = 1.8; ctx.beginPath();
    for (let i = 0; i < shown; i++) { i ? ctx.lineTo(x(i), y(d.probability[i])) : ctx.moveTo(x(i), y(d.probability[i])); }
    ctx.stroke();
    ctx.strokeStyle = '#bec8d7'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(x(shown - 1), top); ctx.lineTo(x(shown - 1), height - bottom); ctx.stroke();
  } else {
    ctx.fillStyle = '#687a90'; ctx.font = '12px sans-serif'; ctx.fillText('Press Play to start the replay', width / 2 - 95, height / 2);
  }
  ctx.font = '9px monospace'; ctx.fillStyle = '#7f90a5';
  ctx.fillText(d.timestamps[0].replace('T', ' ').slice(0, 16), left, height - 7);
  const endLabel = d.timestamps[n - 1].replace('T', ' ').slice(0, 16);
  ctx.fillText(endLabel, width - right - ctx.measureText(endLabel).width, height - 7);
}
$('esa-scenario').onchange = () => task(() => loadEsaScenario($('esa-scenario').value));
$('esa-play').onclick = () => {
  if (esaPlaying()) { stopEsa(); return; }
  const n = esa.data.timestamps.length;
  if (esa.index >= n) { esa.index = 0; esa.position = 0; $('esa-summary').hidden = true; $('esa-review').hidden = true; }
  esa.timer = setInterval(esaTick, 100);
  $('esa-play').textContent = 'Pause replay';
  $('esa-status').textContent = 'Replaying real ESA telemetry (read-only)';
};
$('esa-reset').onclick = () => { if (esa.data) resetEsa(); };
document.querySelector('[data-view="esa"]').addEventListener('click', () => requestAnimationFrame(drawEsa));
window.addEventListener('resize', () => { if (esa.data) drawEsa(); });
(async()=>{try{const health=await api('/api/health');connected=health.status==='ok';$('connection').textContent='Python runtime connected';if(!health.llm_configured)message('notice','Local pipeline ready. Rules baseline is available. Add OPENAI_API_KEY to the server’s .env and restart to run genuine OpenAI RAG / Deep Agents investigations.');const [docs,results]=await Promise.all([api('/api/procedures'),api('/api/results')]);renderProcedures(docs);renderBenchmarks(results);await refreshHistory();try{await loadEsaScenarios();}catch(e){$('esa-status').textContent='ESA replay unavailable: '+e.message;}await loadEsaMetrics();}catch(e){connected=false;try{const [docs,results,record]=await Promise.all([api('/data/procedures.json'),api('/data/results.json'),api('/data/recorded-incident.json')]);recorded=true;['category','fault','seed','severity','mode'].forEach(id=>$(id).disabled=true);$('connection').textContent='Recorded experiment explorer';message('notice','Recorded experiment explorer: these are real saved baseline artifacts, not a live backend. Run the Python application locally for scenario injection, OpenAI investigations and operator-controlled recovery.');$('create').textContent='Recorded baseline run';renderProcedures(docs);renderBenchmarks(results);render(record);$('history').innerHTML='<p class="muted">This hosted explorer shows a recorded baseline incident. Live incident history belongs to the Python application.</p>';}catch{message('error','Backend unavailable. Start the Python server and reload this page.');$('connection').textContent='Runtime disconnected';}}updateControls();drawChart(incident?.telemetry,incident?.executions);})();
