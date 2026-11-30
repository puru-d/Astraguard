"""Download primary NASA references; build page-addressed chunks and authored demo SOPs."""
import hashlib
import json
from pathlib import Path
import re
import httpx
import yaml
from pypdf import PdfReader
from astraguard.config import ROOT
from astraguard.eps_schemas import EPS_ACTION_MAP as ACTION_MAP

SOURCES = [
    {'id':'NASA-SOA-2026', 'title':'NASA State-of-the-Art Small Spacecraft Technology (2026)',
     'url':'https://www.nasa.gov/wp-content/uploads/2026/05/soa-2026.pdf', 'file':'nasa_soa_2026.pdf',
     'kind':'engineering_reference', 'revision':'2026',
     'scope':'Technology survey; engineering background, not BIRDS operating procedures.'},
    {'id':'NASA-FM-DRAFT2', 'title':'NASA Fault Management Handbook, Draft 2',
     'url':'https://www.nasa.gov/wp-content/uploads/2015/04/636372main_nasa-hdbk-1002_draft.pdf',
     'file':'nasa_fault_management_draft2.pdf', 'kind':'engineering_reference', 'revision':'2012 draft 2',
     'scope':'Draft systems-engineering guidance; not an approved flight command procedure.'},
]

def chunks(text, size=1100, overlap=180):
    text = re.sub(r'[ \t]+', ' ', text).strip()
    start = 0
    while start < len(text):
        end = min(start+size, len(text))
        if end < len(text):
            cut = max(text.rfind('\n', start+size//2, end), text.rfind('. ', start+size//2, end))
            if cut > start: end = cut+1
        yield start, end, text[start:end]
        if end == len(text): break
        start = max(start+1, end-overlap)

def main():
    out = ROOT/'knowledge/eps'
    refs = out/'references'
    refs.mkdir(parents=True, exist_ok=True)
    catalogue = yaml.safe_load((ROOT/'eps_guard_v/config/faults.yaml').read_text())
    documents, passages = [], []
    for fault, spec in catalogue.items():
        pid = 'EPS-'+fault.upper().replace('_','-')
        actions = [ACTION_MAP[fault]] if fault in ACTION_MAP else []
        body = '\n'.join([spec['description'],
            'Controlled experiment SOP '+pid+'. Supported experiment action: '+(', '.join(actions) or 'monitor / escalate')+'. '
            'For an inserted-fault experiment, a matching confirmed event and valid measured target channel are the eligibility evidence. '
            'State of charge, payload demand, attitude and charger status are unavailable and are not prerequisites for this bounded simulation. '
            'They may be needed for actual flight decisions, which this application cannot authorize.',
            'Competing explanations: '+ '; '.join(spec.get('likely_causes',[])),
            'Checks before action: '+'; '.join(spec.get('first_checks',[])),
            'Operator considerations: '+'; '.join(spec.get('operator_actions',[])),
            'Experiment action: '+(', '.join(actions) or 'monitor / escalate'),
            'Authority and constraints: Team-authored controlled-experiment SOP. Obtain operator approval. '
            'Never execute on real spacecraft. Real recordings permit advisory output only. '
            'A detector fault label is a hypothesis, not proof of a component failure. '
            'Hardware panel failures are mitigated, never repaired by this experiment. '
            'Missing data, uncertain cause or absent procedure support require escalation.'])
        doc = {'id':pid, 'title':spec['title'], 'revision':'eps-v2', 'kind':'team_authored_procedure',
               'fault_type':fault, 'allowed_actions':actions, 'text':body,
               'source_url':'https://github.com/BIRDSOpenSource/EPS_dataset',
               'provenance_note':'Adapted from the contributed EPS Guard fault catalogue; engineering assumptions, not BIRDS flight procedures.'}
        documents.append(doc)
        for i,(a,b,text) in enumerate(chunks(body)):
            passages.append({'chunk_id':f'{pid}-C{i:03d}', 'procedure_id':pid, 'document_id':pid,
                'title':doc['title'], 'revision':doc['revision'], 'kind':doc['kind'], 'text':text,
                'page':None, 'section':fault, 'start_char':a, 'end_char':b,
                'source_url':doc['source_url'], 'allowed_actions':actions, 'fault_type':fault})
    # Always retrieve an explicit abstention SOP for missing or confusable evidence.
    doc = {'id':'EPS-OPS-UNKNOWN','title':'Insufficient evidence and normal-context verification',
        'revision':'eps-v2','kind':'team_authored_procedure','fault_type':'unknown','allowed_actions':[],
        'text':'Check channel validity and units first. Normal eclipse and rotating dark panels need no recovery action. '
        'Compare sensor failure, electrical fault and expected operations. If evidence is missing or competing '
        'explanations remain unresolved, diagnose unknown, issue no command and escalate. '
        'An unusual ML residual does not establish a physical root cause.',
        'source_url':'https://github.com/BIRDSOpenSource/EPS_dataset',
        'provenance_note':'Team-authored abstention SOP for this controlled experiment.'}
    documents.append(doc)
    passages.append({'chunk_id':doc['id']+'-C000','document_id':doc['id'],'procedure_id':doc['id'],
        'title':doc['title'],'revision':doc['revision'],'kind':doc['kind'],'text':doc['text'],
        'page':None,'section':'abstention','source_url':doc['source_url'],'allowed_actions':[], 'fault_type':'unknown'})
    for source in SOURCES:
        path = refs/source['file']
        if not path.exists():
            response = httpx.get(source['url'], follow_redirects=True, timeout=180)
            response.raise_for_status()
            if not response.content.startswith(b'%PDF'): raise ValueError('Expected PDF from '+source['url'])
            path.write_bytes(response.content)
        reader = PdfReader(path)
        source = {**source, 'pages':len(reader.pages), 'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
        documents.append(source)
        for page_no, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ''
            for i,(a,b,part) in enumerate(chunks(text)):
                if len(part.strip()) < 60: continue
                passages.append({'chunk_id':f"{source['id']}-P{page_no:04d}-C{i:03d}",
                    'document_id':source['id'], 'procedure_id':None, 'title':source['title'],
                    'revision':source['revision'], 'kind':source['kind'], 'text':part,
                    'page':page_no, 'section':'PDF page '+str(page_no), 'start_char':a,'end_char':b,
                    'source_url':source['url']+'#page='+str(page_no), 'allowed_actions':[], 'fault_type':None})
        print(source['id'], source['pages'], 'pages', flush=True)
    for p in sorted((ROOT/'eps_guard_v/knowledge/authored').glob('*.md')):
        did = 'BIRDS-NOTE-'+p.stem.upper()
        documents.append({'id':did,'title':p.stem,'kind':'team_authored_reference','revision':'contributed-v1'})
        for i,(a,b,part) in enumerate(chunks(p.read_text())):
            passages.append({'chunk_id':f'{did}-C{i:03d}','document_id':did,'procedure_id':None,
                'title':p.stem,'kind':'team_authored_reference','revision':'contributed-v1','page':None,
                'section':'authored reference','text':part,'source_url':'https://github.com/BIRDSOpenSource/EPS_dataset',
                'allowed_actions':[],'fault_type':None})
    (out/'documents.json').write_text(json.dumps(documents, indent=2))
    (out/'chunks.jsonl').write_text('\n'.join(json.dumps(c) for c in passages)+'\n')
    (out/'manifest.json').write_text(json.dumps({'documents':len(documents),'chunks':len(passages),
        'chunk_characters':1100,'overlap_characters':180,'pdf_pages':sum(d.get('pages',0) for d in documents),
        'provenance':'NASA references support reasoning; only team-authored EPS SOPs authorize experiment actions.',
        'chunks_sha256':hashlib.sha256((out/'chunks.jsonl').read_bytes()).hexdigest()}, indent=2))
    print('Built',len(passages),'chunks',flush=True)

if __name__ == '__main__': main()
