/* Read saved files only. This module cannot investigate, approve or start a benchmark. */
(() => {
 'use strict';
 const el=id=>document.getElementById(id);
 const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 let loaded=false,loading=false,selection=0;
 async function get(path){
  const response=await fetch('/api/evaluation/'+path);
  if(!response.ok)throw Error('The saved evaluation could not be loaded. Please refresh and try again.');
  return response.json();
 }
 function error(message=''){el('saved-evaluation-error').textContent=message;el('saved-evaluation-error').hidden=!message;}
 async function selectCase(){
  const id=el('saved-case-select').value,version=++selection;
  el('saved-case-detail').textContent='Loading reference…';
  if(!id)return;
  try{
   const value=await get('cases/'+encodeURIComponent(id));
   if(version===selection){el('saved-case-detail').textContent=JSON.stringify(value,null,2);error();}
  }catch(e){if(version===selection){el('saved-case-detail').textContent='Reference unavailable.';error(e.message);}}
 }
 async function load(){
  if(loaded||loading)return;loading=true;error();
  el('saved-evaluation-status').textContent='Loading previously generated results…';
  try{
   const [data,cases]=await Promise.all([get('summary'),get('cases')]);
   const rows=['rules','rag','deepagents'].map(mode=>{
    const r=data.modes[mode];
    return `<tr><td>${escape({rules:'Rules',rag:'RAG',deepagents:'Deep Agents'}[mode])}</td><td>${escape(r.attempted)}</td><td>${escape(r.passed)}</td><td>${escape(r.failed)}</td><td>${escape(r.errors)}</td><td>${r.attempted?(100*r.passed/r.attempted).toFixed(1)+'%':'—'}</td></tr>`;
   }).join('');
   el('saved-evaluation-summary').innerHTML=`<div class="table-wrap"><table><thead><tr><th>Mode</th><th>Selected trials</th><th>Passed</th><th>Failed checks</th><th>Unresolved errors</th><th>Pass rate</th></tr></thead><tbody>${rows}</tbody></table></div><p>${escape(data.unique_cases)} unique cases · ${escape(data.planned_mode_trials)} selected mode results · ${escape(data.total_actual_attempts)} actual attempts, including ${escape(data.retry_attempted)} error-only retries. The first pass had ${escape(data.first_pass_summary.errors)} execution errors; those attempts remain in the evidence.</p>`;
   el('saved-evaluation-limitations').innerHTML=data.limitations.map(value=>'<li>'+escape(value)+'</li>').join('');
   el('saved-evaluation-status').textContent='Previously generated report · no benchmark is running.';
   el('saved-case-select').innerHTML=cases.map(c=>`<option value="${escape(c.case_id)}">${escape(c.case_id)} · ${escape(c.scenario)} · ${escape(c.source_id)}</option>`).join('');
   el('saved-case-select').disabled=!cases.length;
   if(cases.length){el('saved-case-select').value=cases[0].case_id;await selectCase();}
   loaded=true;
  }catch(e){el('saved-evaluation-status').textContent='Saved results unavailable.';error(e.message);}
  finally{loading=false;}
 }
 el('saved-case-select').onchange=selectCase;
 el('saved-report-toggle').onclick=()=>{
  const frame=el('saved-report-frame'),show=frame.hidden;
  if(show&&!frame.getAttribute('src'))frame.setAttribute('src','/api/evaluation/report');
  frame.hidden=!show;el('saved-report-toggle').setAttribute('aria-expanded',String(show));
  el('saved-report-toggle').textContent=show?'Hide embedded report':'Show report on this page';
 };
 document.addEventListener('astraguard:viewchange',event=>{if(event.detail==='saved-evaluation')load();});
})();
