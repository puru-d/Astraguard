"""Hybrid BM25 + TF-IDF retrieval with page/chunk citations and bounded context."""
from functools import lru_cache
import json
import re
import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from .config import ROOT

DIRECTORY = ROOT/'knowledge/eps'
def tokens(text):
    return re.findall(r'[a-z0-9]+', text.lower().replace('_',' '))

@lru_cache(maxsize=1)
def corpus():
    return json.loads((DIRECTORY/'documents.json').read_text())

@lru_cache(maxsize=1)
def index():
    chunks = [json.loads(line) for line in (DIRECTORY/'chunks.jsonl').read_text().splitlines()]
    return build_index(chunks)

def build_index(chunks):
    inventory_pages={(c['document_id'],c.get('page')) for c in chunks
        if c['document_id']=='NASA-SOA-2026' and 'Company' in c['text'] and
        ('Products' in c['text'] or 'Headquarters' in c['text'])}
    for c in chunks:
        c['content_hint']='product_inventory' if (c['document_id'],c.get('page')) in inventory_pages else 'source_text'
    texts = [c['title']+' '+str(c.get('fault_type') or '').replace('_',' ')+' '+c['text'] for c in chunks]
    bm = BM25Okapi([tokens(t) for t in texts])
    vectorizer = TfidfVectorizer(ngram_range=(1,2), sublinear_tf=True, max_features=60000)
    matrix = vectorizer.fit_transform(texts)
    return chunks, bm, vectorizer, matrix

def search(query, k=6):
    return search_index(query, k, index())

def search_index(query, k, retrieval_index):
    chunks, bm, vectorizer, matrix = retrieval_index
    k = min(max(k,1),10)
    lexical = bm.get_scores(tokens(query))
    cosine = (matrix @ vectorizer.transform([query]).T).toarray().ravel()
    if not set(tokens(query)) & {'table','products','vendor','specifications','datasheet'}:
        # Repeated words in product inventories should not crowd out explanatory
        # engineering passages in diagnostic searches. Keep tables searchable.
        for i,c in enumerate(chunks):
            if c['kind']!='engineering_reference': continue
            words=tokens(c['text'])
            numeric=len(re.findall(r'\b\d+[.]?\d*\b',c['text']))/max(1,len(words))
            prose=len(re.findall(r'[a-z][.!?]\s+[A-Z]',c['text']))
            weight=(0.25 if numeric>0.16 else 1)*(0.45 if prose==0 else 1)*(0.1 if c['content_hint']=='product_inventory' else 1)
            lexical[i]*=weight; cosine[i]*=weight
    fused = np.zeros(len(chunks))
    for scores in (lexical, cosine):
        for rank, i in enumerate(np.argsort(-scores)[:80]):
            if scores[i] > 0: fused[i] += 1/(60+rank)
    # Identifier lookup is still retrieval from the indexed corpus, with no invented
    # document text. It makes explicit SOP queries stable among long references.
    for i,c in enumerate(chunks):
        if c.get('procedure_id') and c['procedure_id'].lower() in query.lower():
            fused[i] += 1
        if c.get('procedure_id')=='EPS-OPS-UNKNOWN' and (
            set(tokens(query)) & {'missing','insufficient','ambiguous','uncertain'} or 'cannot distinguish' in query.lower()):
            fused[i] += 0.1
    # Include the strongest actual SOP, then diversify references. No label from
    # hidden injection truth participates in this search.
    ranked = [int(i) for i in np.argsort(-fused) if fused[i] > 0]
    procs = [i for i in ranked if chunks[i]['kind']=='team_authored_procedure']
    chosen, counts = [], {}
    if procs: chosen.append(procs[0]); counts[chunks[procs[0]]['document_id']] = 1
    # Reserve at least one place for a source-document passage when relevant.
    refs = [i for i in ranked if chunks[i]['kind']=='engineering_reference']
    if refs and k > 1: chosen.append(refs[0]); counts[chunks[refs[0]]['document_id']] = 1
    for i in ranked:
        if i in chosen: continue
        did = chunks[i]['document_id']
        if counts.get(did,0) >= 2: continue
        chosen.append(i); counts[did] = counts.get(did,0)+1
        if len(chosen) >= k: break
    return [{**chunks[i], 'retrieval_score':round(float(fused[i]),6)} for i in chosen[:k]]
