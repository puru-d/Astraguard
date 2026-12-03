"""Local normalized vector index and cached OpenAI query embeddings. No vector service."""
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from threading import Lock
import numpy as np
from .config import ROOT, RUNTIME_DIR
from .observability import span, finish

DIRECTORY=ROOT/'knowledge/eps/embeddings'
CHUNKS=ROOT/'knowledge/eps/chunks.jsonl'
QUERY_LOCK=Lock()
TEMPLATE_VERSION='title-fault-text-v1'

class EmbeddingUnavailable(RuntimeError):
    pass

def document_text(chunk):
    return chunk['title']+' '+str(chunk.get('fault_type') or '').replace('_',' ')+' '+chunk['text']

def normalize(vectors):
    vectors=np.asarray(vectors,dtype=np.float32)
    if vectors.ndim!=2 or not np.isfinite(vectors).all():
        raise EmbeddingUnavailable('Invalid embedding matrix')
    lengths=np.linalg.norm(vectors,axis=1,keepdims=True)
    if np.any(lengths<1e-8):raise EmbeddingUnavailable('Zero-length embedding')
    return vectors/lengths

def request_embeddings(texts,model,dimensions):
    if not os.getenv('OPENAI_API_KEY'):raise EmbeddingUnavailable('OPENAI_API_KEY is not configured')
    from openai import OpenAI
    try:
        response=OpenAI(timeout=60,max_retries=2).embeddings.create(
            input=texts,model=model,dimensions=dimensions,encoding_format='float')
        items=sorted(response.data,key=lambda d:d.index)
        if len(items)!=len(texts) or [d.index for d in items]!=list(range(len(texts))):
            raise EmbeddingUnavailable('Embedding response alignment mismatch')
        matrix=normalize([d.embedding for d in items])
        if matrix.shape!=(len(texts),dimensions):raise EmbeddingUnavailable('Embedding dimension mismatch')
        return matrix,int(response.usage.total_tokens)
    except EmbeddingUnavailable:raise
    except Exception as error:
        raise EmbeddingUnavailable('Embedding provider request failed ('+type(error).__name__+')') from error

@lru_cache(maxsize=2)
def _load(manifest_bytes,corpus_sha):
    meta=json.loads(manifest_bytes)
    if meta['corpus_sha256']!=corpus_sha or meta['input_template']!=TEMPLATE_VERSION:
        raise EmbeddingUnavailable('Embedding index is stale; run scripts.build_embeddings')
    path=DIRECTORY/'vectors.npy'
    if hashlib.sha256(path.read_bytes()).hexdigest()!=meta['vectors_sha256']:
        raise EmbeddingUnavailable('Embedding index checksum mismatch')
    matrix=np.load(path,allow_pickle=False)
    if matrix.shape!=(len(meta['chunk_ids']),meta['dimensions']) or not np.isfinite(matrix).all():
        raise EmbeddingUnavailable('Embedding index shape/value mismatch')
    if not np.allclose(np.linalg.norm(matrix,axis=1),1,atol=1e-4):
        raise EmbeddingUnavailable('Embedding index is not normalized')
    matrix.setflags(write=False)
    return matrix,meta

def load_index():
    try:
        return _load((DIRECTORY/'manifest.json').read_bytes(),hashlib.sha256(CHUNKS.read_bytes()).hexdigest())
    except (OSError,ValueError,KeyError) as error:
        raise EmbeddingUnavailable('Embedding index unavailable; run python -m scripts.build_embeddings') from error

def query_key(query,model,dimensions):
    return hashlib.sha256(json.dumps([model,dimensions,query],ensure_ascii=False).encode()).hexdigest()

def cache_path():
    RUNTIME_DIR.mkdir(parents=True,exist_ok=True)
    return RUNTIME_DIR/'query_embeddings.sqlite'

def _connect():
    db=sqlite3.connect(cache_path(),timeout=20)
    db.execute('CREATE TABLE IF NOT EXISTS query_vectors (key TEXT PRIMARY KEY, vector BLOB NOT NULL)')
    return db

def cache_query(query,model,dimensions,vector):
    vector=normalize([vector])[0]
    if len(vector)!=dimensions:raise EmbeddingUnavailable('Query cache dimension mismatch')
    db=_connect()
    try:
        with db:db.execute('INSERT OR REPLACE INTO query_vectors VALUES (?,?)',
                          (query_key(query,model,dimensions),vector.tobytes()))
    finally:db.close()

def query_embedding(query,model,dimensions):
    query=' '.join(query.split())
    with span('Embed retrieval query',inputs={'query':query,'model':model,'dimensions':dimensions},run_type='embedding') as run:
        # Serialize cache misses so simultaneous identical requests do not duplicate API usage.
        with QUERY_LOCK:
            db=_connect()
            try:row=db.execute('SELECT vector FROM query_vectors WHERE key=?',
                               (query_key(query,model,dimensions),)).fetchone()
            finally:db.close()
            if row:
                if len(row[0])!=dimensions*np.dtype(np.float32).itemsize:
                    raise EmbeddingUnavailable('Invalid cached query embedding')
                vector=np.frombuffer(row[0],dtype=np.float32)
                if len(vector)!=dimensions or not np.isfinite(vector).all() or not np.isclose(np.linalg.norm(vector),1,atol=1e-4):
                    raise EmbeddingUnavailable('Invalid cached query embedding')
                finish(run,{'cache_hit':True,'dimensions':dimensions})
                return vector
            vectors,usage=request_embeddings([query],model,dimensions)
            cache_query(query,model,dimensions,vectors[0])
            finish(run,{'cache_hit':False,'dimensions':dimensions,'input_tokens':usage})
            return vectors[0]

def similarity(query,chunks):
    matrix,meta=load_index()
    if [c['chunk_id'] for c in chunks]!=meta['chunk_ids']:
        raise EmbeddingUnavailable('Embedding chunk order mismatch')
    try:vector=query_embedding(query,meta['model'],meta['dimensions'])
    except sqlite3.Error as error:
        raise EmbeddingUnavailable('Query embedding cache unavailable ('+type(error).__name__+')') from error
    return matrix@vector,meta

def status():
    try:
        _,meta=load_index()
        return {'ready':True,'model':meta['model'],'dimensions':meta['dimensions'],
                'chunks':len(meta['chunk_ids']),'storage':'local NumPy cosine-similarity index'}
    except EmbeddingUnavailable:
        return {'ready':False,'setup_command':'python -m scripts.build_embeddings'}
