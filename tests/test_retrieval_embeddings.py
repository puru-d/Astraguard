"""Embedding retrieval correctness, cache safety, provenance and honest evaluation."""
import hashlib
import json
import sqlite3
import numpy as np
import pytest
from astraguard import embeddings as emb
from astraguard import eps_knowledge as kb
from scripts.evaluate_retrieval import score_case


def test_query_embedding_is_cached_and_new_queries_are_embedded_once(tmp_path,monkeypatch):
    monkeypatch.setattr(emb,'RUNTIME_DIR',tmp_path)
    calls=[]
    def provider(texts,model,dimensions):
        calls.append(texts);return emb.normalize([[3.,4.]]),5
    monkeypatch.setattr(emb,'request_embeddings',provider)
    a=emb.query_embedding('  one   panel failed ','test-model',2)
    b=emb.query_embedding('one panel failed','test-model',2)
    np.testing.assert_allclose(a,b)
    assert calls==[['one panel failed']]
    emb.query_embedding('another query','test-model',2)
    assert len(calls)==2


def test_cache_rejects_corrupt_dimensions(tmp_path,monkeypatch):
    monkeypatch.setattr(emb,'RUNTIME_DIR',tmp_path)
    emb.cache_query('query','test-model',2,[1.,0.])
    with sqlite3.connect(emb.cache_path()) as db:
        db.execute('UPDATE query_vectors SET vector=?',(np.array([1.],dtype=np.float32).tobytes(),))
    with pytest.raises(emb.EmbeddingUnavailable,match='cached query'):
        emb.query_embedding('query','test-model',2)


def test_index_rejects_changed_corpus_or_vector_file(tmp_path,monkeypatch):
    chunks=tmp_path/'chunks.jsonl';chunks.write_text('original corpus')
    directory=tmp_path/'index';directory.mkdir()
    vectors=directory/'vectors.npy';np.save(vectors,np.array([[1.,0.]],dtype=np.float32))
    meta={'corpus_sha256':hashlib.sha256(chunks.read_bytes()).hexdigest(),
          'input_template':emb.TEMPLATE_VERSION,'vectors_sha256':hashlib.sha256(vectors.read_bytes()).hexdigest(),
          'chunk_ids':['one'],'dimensions':2,'model':'test-model'}
    manifest=directory/'manifest.json';manifest.write_text(json.dumps(meta))
    monkeypatch.setattr(emb,'CHUNKS',chunks);monkeypatch.setattr(emb,'DIRECTORY',directory);emb._load.cache_clear()
    assert emb.load_index()[0].shape==(1,2)
    chunks.write_text('changed corpus')
    with pytest.raises(emb.EmbeddingUnavailable,match='stale'):emb.load_index()
    chunks.write_text('original corpus');vectors.write_bytes(b'corrupt')
    emb._load.cache_clear()
    with pytest.raises(emb.EmbeddingUnavailable,match='checksum'):emb.load_index()
    emb._load.cache_clear()


def test_failed_semantic_retrieval_has_explicit_fallback_and_strict_benchmark_raises(monkeypatch):
    def unavailable(*a,**k):raise emb.EmbeddingUnavailable('Index is stale')
    monkeypatch.setattr(emb,'similarity',unavailable)
    with pytest.warns(RuntimeWarning,match='labelled lexical fallback'):
        got=kb.search('solar panel open circuit',method='semantic')
    assert got and all(c['retrieval_method']=='lexical_fallback' for c in got)
    assert all(c['requested_retrieval_method']=='semantic' for c in got)
    with pytest.raises(emb.EmbeddingUnavailable):kb.search('solar panel open circuit',method='semantic',allow_fallback=False)


def test_semantic_ranking_uses_similarity_and_keeps_real_chunk_provenance(monkeypatch):
    base={'revision':'v1','text':'reference text','source_url':'https://example.test/source',
          'allowed_actions':[],'fault_type':None,'content_hint':'source_text'}
    chunks=[{**base,'chunk_id':'wrong','document_id':'wrong','procedure_id':'wrong','kind':'team_authored_procedure','title':'Battery'},
            {**base,'chunk_id':'right','document_id':'right','procedure_id':'right','kind':'team_authored_procedure','title':'Panel'},
            {**base,'chunk_id':'reference','document_id':'NASA-FM','procedure_id':None,'kind':'engineering_reference','title':'Reference','page':19}]
    class BM:
        def get_scores(self,q):return np.array([10.,1.,.1])
    monkeypatch.setattr(kb,'index',lambda:(chunks,BM(),None,None))
    monkeypatch.setattr(kb,'reference_weights',lambda:np.ones(3))
    monkeypatch.setattr(emb,'similarity',lambda q,cs:(np.array([.1,.95,.6]),{'model':'test-model'}))
    got=kb.search('a branch no longer supplies electricity',k=3,method='semantic',allow_fallback=False)
    assert got[0]['chunk_id']=='right'
    assert got[0]['semantic_similarity']==.95
    assert got[1]['page']==19 and got[1]['source_url']==base['source_url']
    assert got[1]['allowed_actions']==[] and got[1]['procedure_id'] is None


def test_chunk_order_mismatch_is_rejected_before_scoring(monkeypatch):
    monkeypatch.setattr(emb,'load_index',lambda:(np.eye(2),{'chunk_ids':['a','b'],'model':'test','dimensions':2}))
    with pytest.raises(emb.EmbeddingUnavailable,match='order'):
        emb.similarity('query',[{'chunk_id':'b'},{'chunk_id':'a'}])


def test_document_duplicates_do_not_inflate_recall_and_reference_requires_actual_passage():
    case={'target':'procedure_document','relevant_documents':{'correct':3}}
    got=[{'document_id':'wrong'},{'document_id':'correct'},{'document_id':'correct'}]
    metrics=score_case(case,got)
    assert metrics['recall_at_6']==1 and metrics['mrr_at_6']==.5
    assert metrics['ndcg_at_6']==pytest.approx(.6309297536)
    reference={'target':'source_chunk','relevant_chunks':{'NASA-P0018-C000':3}}
    assert not score_case(reference,[{'chunk_id':'NASA-P0099-C000'}])['hit_at_6']


def test_invalid_method_and_empty_query_do_not_call_embedding_provider(monkeypatch):
    def forbidden(*a,**k):raise AssertionError('Provider should not be called')
    monkeypatch.setattr(emb,'similarity',forbidden)
    assert kb.search('  ',method='semantic')==[]
    with pytest.raises(ValueError):kb.search('panel',method='invented')
