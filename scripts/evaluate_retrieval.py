"""Evaluate frozen production retrieval methods; choose default on dev only."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time
import numpy as np
from langsmith import tracing_context
from astraguard.config import ROOT
from astraguard.eps_knowledge import search,CONFIG
from astraguard.eps_knowledge_lexical import search as frozen_baseline

METHODS=['lexical','semantic','hybrid']

def score_case(case,chunks,k=6):
    if case['target']=='procedure_document':
        # Parent-document relevance: repeated chunks from a document count once.
        ranking=list(dict.fromkeys(c['document_id'] for c in chunks))
        labels=case['relevant_documents']
    else:
        ranking=[c['chunk_id'] for c in chunks]
        labels=case['relevant_chunks']
    grades=[labels.get(key,0) for key in ranking[:k]]
    dcg=sum((2**g-1)/math.log2(i+2) for i,g in enumerate(grades))
    ideal=sum((2**g-1)/math.log2(i+2) for i,g in enumerate(sorted(labels.values(),reverse=True)[:k]))
    hits=[i for i,g in enumerate(grades) if g>0]
    return {'hit_at_1':bool(grades and grades[0]>0),'hit_at_3':any(g>0 for g in grades[:3]),
            'hit_at_6':bool(hits),'recall_at_6':sum(g>0 for g in grades)/len(labels),
            'mrr_at_6':1/(hits[0]+1) if hits else 0,'ndcg_at_6':dcg/ideal if ideal else 0,
            'ranked_keys':ranking}

def summarize(rows):
    if not rows:return {'n':0}
    names=['hit_at_1','hit_at_3','hit_at_6','recall_at_6','mrr_at_6','ndcg_at_6']
    return {'n':len(rows),**{name:float(np.mean([r[name] for r in rows])) for name in names},
            'warm_latency_p50_ms':float(np.median([r['latency_ms'] for r in rows]))}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--select-default',action='store_true')
    args=parser.parse_args();path=ROOT/'benchmarks/retrieval_v3.json';raw=path.read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    if digest!=path.with_suffix('.sha256').read_text().strip():raise RuntimeError('Frozen retrieval benchmark checksum mismatch')
    benchmark=json.loads(raw)
    corpus=ROOT/'knowledge/eps/chunks.jsonl'
    if hashlib.sha256(corpus.read_bytes()).hexdigest()!=benchmark['corpus_sha256']:raise RuntimeError('Benchmark corpus changed')
    chunkmap={c['chunk_id']:c for c in map(json.loads,corpus.read_text().splitlines())}
    for case in benchmark['cases']:
        for cid,evidence in case.get('label_evidence',{}).items():
            assert evidence['excerpt'] in chunkmap[cid]['text']
    rows=[]
    # Evaluation avoids polluting application traces; query embeddings were cached
    # by the build step. Strict retrieval never disguises a failure as another mode.
    with tracing_context(enabled=False):
        for method in METHODS:
            for case in benchmark['cases']:
                start=time.perf_counter();chunks=search(case['query'],6,method=method,allow_fallback=False)
                elapsed=(time.perf_counter()-start)*1000
                if method=='lexical':
                    assert [c['chunk_id'] for c in chunks]==[c['chunk_id'] for c in frozen_baseline(case['query'],6)]
                metrics=score_case(case,chunks)
                rows.append({'case_id':case['id'],'split':case['split'],'kind':case['kind'],
                    'target':case['target'],'query':case['query'],'method':method,'latency_ms':round(elapsed,3),
                    **metrics,'chunks':[{key:c.get(key) for key in ['chunk_id','document_id','page','kind',
                        'retrieval_score','semantic_similarity','embedding_model','retrieval_method']} for c in chunks]})
            print(method,summarize([r for r in rows if r['method']==method and r['split']=='dev']),flush=True)
    summaries={m:{split:summarize([r for r in rows if r['method']==m and r['split']==split])
                  for split in ['dev','test']} for m in METHODS}
    tie_order={'lexical':2,'hybrid':1,'semantic':0}
    selected=max(METHODS,key=lambda m:(summaries[m]['dev']['ndcg_at_6'],summaries[m]['dev']['recall_at_6'],
        summaries[m]['dev']['mrr_at_6'],tie_order[m]))
    report={'version':'eps-retrieval-v3','benchmark_sha256':digest,'corpus_sha256':benchmark['corpus_sha256'],
        'selection_protocol':benchmark['selection_protocol'],'selected_on_dev':selected,
        'latency_protocol':'Warm cached query embeddings; first query per method also includes index initialization. Provider embedding creation latency is recorded separately in the embedding build artifacts.',
        'judgment_protocol':benchmark['annotation_protocol'],'limitations':benchmark['limitations'],
        'summaries':summaries,
        'test_by_kind':{m:{kind:summarize([r for r in rows if r['method']==m and r['split']=='test' and r['kind']==kind])
                           for kind in sorted({r['kind'] for r in rows if r['split']=='test'})} for m in METHODS},
        'baseline_exact_ranking_preserved':True,'cases':rows}
    destination=ROOT/'reports/retrieval_comparison_v3.json'
    destination.write_text(json.dumps(report,indent=2))
    if args.select_default:
        CONFIG.write_text(json.dumps({'default_method':selected,'selected_using':'dev queries only',
            'comparison_report':str(destination.relative_to(ROOT)),'benchmark_sha256':digest,
            'corpus_sha256':benchmark['corpus_sha256']},indent=2))
    print('Selected on dev:',selected,flush=True)
    for m in METHODS:print('Held-out wording:',m,summaries[m]['test'],flush=True)

if __name__=='__main__':main()
