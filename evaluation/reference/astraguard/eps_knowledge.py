"""Versioned lexical, semantic and BM25+dense retrieval with shared authority controls."""
from functools import lru_cache
import json
import os
import re
import warnings
import numpy as np
from .eps_knowledge_lexical import DIRECTORY, corpus, index, tokens
from . import embeddings

METHODS=('lexical','semantic','hybrid')
CONFIG=DIRECTORY/'retrieval_config.json'

def configured_method():
    override=os.getenv('EPS_RETRIEVAL_MODE','').strip()
    if override:return override
    if CONFIG.exists():return json.loads(CONFIG.read_text())['default_method']
    return 'lexical'

@lru_cache(maxsize=1)
def reference_weights():
    chunks,_,_,_=index();weights=np.ones(len(chunks))
    for i,c in enumerate(chunks):
        if c['kind']!='engineering_reference':continue
        numeric=len(re.findall(r'\b\d+[.]?\d*\b',c['text']))/max(1,len(tokens(c['text'])))
        prose=len(re.findall(r'[a-z][.!?]\s+[A-Z]',c['text']))
        weights[i]=(0.25 if numeric>0.16 else 1)*(0.45 if prose==0 else 1)*(0.1 if c['content_hint']=='product_inventory' else 1)
    return weights

def _rrf(score_arrays):
    fused=np.zeros(len(score_arrays[0]))
    for scores in score_arrays:
        for rank,i in enumerate(np.argsort(-scores)[:80]):
            if scores[i]>0:fused[i]+=1/(60+rank)
    return fused

def _choose(query,scores,k,chunks):
    # Same exact-ID, abstention and diversity controls as the preserved baseline.
    for i,c in enumerate(chunks):
        if c.get('procedure_id') and c['procedure_id'].lower() in query.lower():scores[i]+=1
        if c.get('procedure_id')=='EPS-OPS-UNKNOWN' and (
            set(tokens(query))&{'missing','insufficient','ambiguous','uncertain'} or 'cannot distinguish' in query.lower()):scores[i]+=.1
    ranked=[int(i) for i in np.argsort(-scores) if scores[i]>0]
    procs=[i for i in ranked if chunks[i]['kind']=='team_authored_procedure']
    refs=[i for i in ranked if chunks[i]['kind']=='engineering_reference']
    chosen=[];counts={}
    if procs:chosen.append(procs[0]);counts[chunks[procs[0]]['document_id']]=1
    if refs and k>1:chosen.append(refs[0]);counts[chunks[refs[0]]['document_id']]=1
    for i in ranked:
        if i in chosen:continue
        did=chunks[i]['document_id']
        if counts.get(did,0)>=2:continue
        chosen.append(i);counts[did]=counts.get(did,0)+1
        if len(chosen)>=k:break
    return chosen[:k]

def search(query,k=6,method=None,*,allow_fallback=True):
    method=method or configured_method()
    if method not in METHODS:raise ValueError('Retrieval method must be lexical, semantic or hybrid')
    if not query.strip():return []
    k=min(max(k,1),10)
    if method=='lexical':
        from .eps_knowledge_lexical import search as baseline
        return [{**c,'retrieval_method':'lexical','score_type':'reciprocal_rank_fusion'} for c in baseline(query,k)]
    chunks,bm,_,_=index()
    try:dense,meta=embeddings.similarity(query,chunks)
    except embeddings.EmbeddingUnavailable as error:
        if not allow_fallback:raise
        warnings.warn(str(error)+'; using explicitly labelled lexical fallback.',RuntimeWarning,stacklevel=2)
        return [{**c,'retrieval_method':'lexical_fallback','requested_retrieval_method':method,
                 'fallback_reason':str(error)} for c in search(query,k,method='lexical')]
    raw_cosine=dense.copy()
    dense=np.maximum(dense,0)
    lexical=bm.get_scores(tokens(query))
    if not set(tokens(query))&{'table','products','vendor','specifications','datasheet'}:
        weights=reference_weights();dense=dense*weights;lexical=lexical*weights
    # RRF gives sparse and dense rankings equal scale. Semantic uses dense ranking
    # alone, plus the same explicitly declared production controls as all methods.
    fused=_rrf([dense] if method=='semantic' else [lexical,dense])
    chosen=_choose(query,fused,k,chunks)
    return [{**chunks[i],'retrieval_score':round(float(fused[i]),6),
             'semantic_similarity':round(float(raw_cosine[i]),6),'retrieval_method':method,
             'score_type':'reciprocal_rank_fusion','embedding_model':meta['model']} for i in chosen]

def retrieval_status():
    return {'configured_method':configured_method(),'available_methods':list(METHODS),
            'embeddings':embeddings.status(),'fallback':'explicitly labelled lexical retrieval on embedding failure'}
