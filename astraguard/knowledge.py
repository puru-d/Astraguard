"""Section-level lexical retrieval with provenance; no invented PDF citations."""
import json
from functools import lru_cache
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from .config import ROOT

@lru_cache(maxsize=1)
def corpus():
    return json.loads((ROOT / "knowledge/procedures.json").read_text())

@lru_cache(maxsize=1)
def index():
    chunks = []
    for doc in corpus():
        for section in ("trigger", "diagnostic_checks", "constraints"):
            chunks.append({"procedure_id": doc["id"], "revision": doc["revision"], "title": doc["title"], "section": section, "text": doc[section], "source_url": doc["source_url"], "kind": doc["kind"], "allowed_actions": doc["allowed_actions"]})
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    matrix = vectorizer.fit_transform([c["title"] + " " + c["text"] for c in chunks])
    return chunks, vectorizer, matrix

def search(query, k=5):
    chunks, vectorizer, matrix = index()
    scores = cosine_similarity(vectorizer.transform([query]), matrix)[0]
    ids = scores.argsort()[::-1][:min(max(k, 1), 12)]
    return [{**chunks[i], "retrieval_score": round(float(scores[i]), 5)} for i in ids if scores[i] > 0]

@lru_cache(maxsize=1)
def reference_index():
    # Published sources only. Entries marked "not yet reviewed" are context, not procedure.
    refs = json.loads((ROOT / "knowledge/esa_references.json").read_text())
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    matrix = vectorizer.fit_transform([r["title"] + " " + r["text"] for r in refs])
    return refs, vectorizer, matrix

def search_references(query, k=3):
    refs, vectorizer, matrix = reference_index()
    scores = cosine_similarity(vectorizer.transform([query]), matrix)[0]
    ids = scores.argsort()[::-1][:min(max(k, 1), len(refs))]
    return [{**refs[i], "retrieval_score": round(float(scores[i]), 5)} for i in ids if scores[i] > 0]
