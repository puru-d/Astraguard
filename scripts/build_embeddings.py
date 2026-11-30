"""Embed the immutable chunk corpus once; reuse unchanged indexes and query cache."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import time
import numpy as np
from astraguard.embeddings import (DIRECTORY,CHUNKS,TEMPLATE_VERSION,document_text,
    request_embeddings,load_index,cache_query)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--model',default='text-embedding-3-small')
    p.add_argument('--dimensions',type=int,default=1536)
    p.add_argument('--batch-size',type=int,default=64)
    p.add_argument('--queries',type=Path,help='Optionally cache all queries in a frozen evaluation manifest')
    args=p.parse_args()
    if args.batch_size<1 or args.dimensions<1:p.error('Batch size and dimensions must be positive')
    DIRECTORY.mkdir(parents=True,exist_ok=True)
    chunks=[json.loads(l) for l in CHUNKS.read_text().splitlines()]
    corpus_sha=hashlib.sha256(CHUNKS.read_bytes()).hexdigest()
    reusable=False
    try:
        _,old=load_index()
        reusable=old['model']==args.model and old['dimensions']==args.dimensions
    except RuntimeError:pass
    if reusable:print('Existing corpus index matches; no document embedding requests.',flush=True)
    else:
        start=time.perf_counter();vectors=[];usage=0
        # Cache successful batches to resume after a failed provider request.
        stage=DIRECTORY/'.build';stage.mkdir(exist_ok=True)
        signature=hashlib.sha256(json.dumps([corpus_sha,args.model,args.dimensions,args.batch_size]).encode()).hexdigest()[:16]
        for i in range(0,len(chunks),args.batch_size):
            path=stage/f'{signature}-{i:05d}.npz'
            if path.exists():
                with np.load(path,allow_pickle=False) as saved:
                    matrix=saved['vectors'];tokens=int(saved['tokens'])
            else:
                matrix,tokens=request_embeddings([document_text(c) for c in chunks[i:i+args.batch_size]],args.model,args.dimensions)
                np.savez(path,vectors=matrix,tokens=tokens)
            vectors.append(matrix);usage+=tokens
            print('Embedded',min(i+args.batch_size,len(chunks)),'/',len(chunks),flush=True)
        path=DIRECTORY/'vectors.npy'
        temporary=DIRECTORY/'vectors.build.npy';np.save(temporary,np.concatenate(vectors),allow_pickle=False)
        temporary.replace(path)
        metadata={'model':args.model,'dimensions':args.dimensions,'input_template':TEMPLATE_VERSION,
            'corpus_sha256':corpus_sha,'chunk_ids':[c['chunk_id'] for c in chunks],
            'vectors_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'input_tokens':usage,
            'build_elapsed_s':round(time.perf_counter()-start,3),'created_utc':datetime.now(timezone.utc).isoformat(),
            'storage':'normalized float32 matrix; exact cosine search; no external vector database'}
        (DIRECTORY/'manifest.json').write_text(json.dumps(metadata,indent=2))
        print('Saved corpus embedding index; input tokens:',usage,flush=True)
    if args.queries:
        cases=json.loads(args.queries.read_text())['cases']
        queries=list(dict.fromkeys(' '.join(c['query'].split()) for c in cases))
        start=time.perf_counter();vectors,usage=request_embeddings(queries,args.model,args.dimensions)
        for q,v in zip(queries,vectors):cache_query(q,args.model,args.dimensions,v)
        (DIRECTORY/'benchmark_query_build.json').write_text(json.dumps({'manifest':args.queries.name,
            'manifest_sha256':hashlib.sha256(args.queries.read_bytes()).hexdigest(),'query_count':len(queries),
            'input_tokens':usage,'batch_elapsed_s':round(time.perf_counter()-start,3)},indent=2))
        print('Cached benchmark queries:',len(queries),'tokens:',usage,flush=True)

if __name__=='__main__':main()
