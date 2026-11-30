# Retrieval v3: lexical, semantic and sparse/dense comparison

The application now supports three retrieval modes:

| Mode | Ranking inputs | Storage |
|---|---|---|
| `lexical` | Preserved BM25 + TF-IDF rank fusion | Existing local chunks and in-memory sparse index |
| `semantic` | OpenAI embedding cosine ranking | Local normalized NumPy matrix |
| `hybrid` | BM25 + embedding rankings, fused with reciprocal rank | Same local sparse and dense indexes |

All modes retain explicit SOP-ID lookup, missing-evidence routing, source diversity and procedure-authority controls. Semantic mode is therefore embedding ranking with the shared production controls, not a completely unfiltered vector-only benchmark. NASA passages remain references rather than executable procedures.

## Selected default

The default is **semantic**, selected using the development split's mean nDCG@6 before applying the selected method to the held-out wording report. BM25 plus embeddings was implemented and evaluated; it did not win this comparison. `knowledge/eps/retrieval_config.json` records the choice and benchmark fingerprint. `EPS_RETRIEVAL_MODE` can override it without changing the evaluator.

| Method | Development nDCG@6 | Test nDCG@6 | Test hit@6 | Test MRR@6 |
|---|---:|---:|---:|---:|
| Preserved BM25 + TF-IDF | 0.789 | 0.624 | 68.6% | 0.608 |
| Semantic embeddings | **0.815** | **0.782** | **91.4%** | **0.762** |
| BM25 + embeddings | 0.785 | 0.762 | 85.7% | 0.744 |

Hit@6 is the fraction of queries whose returned context contains at least one judged-relevant result. Recall@6 additionally measures coverage when multiple results were labeled relevant. nDCG rewards useful results appearing earlier; MRR records the reciprocal rank of the first relevant result. These are retrieval metrics, not anomaly detection or agent task-success metrics.

## Frozen benchmark

`benchmarks/retrieval_v3.json` was written and checksummed before any embedding retrieval results were examined. It contains 52 team-authored queries: 17 development and 35 test. There are literal descriptions, paraphrases, confusable explanations, benign/missing-data cases and questions targeting specific NASA passages. One rotating wording per procedure enters development; the remaining wordings enter test. The split holds out wording, not entire fault families or documents.

SOP cases judge parent-document relevance and deduplicate repeated chunks from the same document. Reference cases judge the specific supporting chunks listed in the manifest, with page and excerpt evidence. Labels are incomplete and are not independent expert judgments. Related queries share corpus documents and are not statistically independent trials.

The old retriever remains in `astraguard/eps_knowledge_lexical.py`; all 52 baseline rankings were verified against that preserved implementation. The earlier eleven-query report is also preserved at `reports/eps_retrieval_lexical_v2.json`.

No ranking weights were retuned after inspecting the test results. The three semantic test misses remain in the report: one benign orbital-night query and two reference-passage questions. Reference-passage hit@6 was 2/4 on test, so the overall 91.4% must not be presented as general NASA-document understanding or answer faithfulness. Original lexical retrieval found relevant results in 1/4 reference tests. More human-reviewed source questions and downstream answer evaluation remain useful.

## Embedding index and query path

The corpus contains 2,138 chunks. Each chunk's title, candidate fault tag where present, and body are embedded with `text-embedding-3-small`, using 1,536 dimensions. The build used 507,818 input tokens. The normalized float32 matrix occupies 13,136,000 bytes, approximately 12.5 MiB. These are recorded measurements, not cost estimates.

The build manifest binds ordered chunk IDs, corpus SHA-256, vector-file SHA-256, model, dimension count and input-template version. Index files use NumPy with pickle disabled. A corpus, checksum or chunk-order mismatch causes an explicit failure rather than scoring the wrong text under a citation ID.

For a new search, the query is embedded using the same model and dimensions. Dot products against the normalized corpus vectors provide exact cosine similarities. Cached query embeddings avoid repeating provider calls for identical model/dimension/query combinations. They live in an ignored SQLite file under `data/runtime/`; this is a local cache, not a vector database service.

The `semantic_similarity` result field is the raw cosine similarity. The final `retrieval_score` represents reciprocal-rank fusion plus the declared production controls, so it must not be read as a probability or a raw cosine. Product-inventory/no-prose penalties affect diagnostic ranking while raw similarity remains available for inspection.

If embeddings are unavailable, production searches return an explicitly labeled `lexical_fallback` with the requested method and reason. Evaluation uses strict mode and fails rather than counting a fallback as an embedding result. Investigation tools and LangSmith traces expose the method actually used.

## Reproduce

```bash
.venv/bin/python -m scripts.build_embeddings --queries benchmarks/retrieval_v3.json
.venv/bin/python -m scripts.evaluate_retrieval --select-default
.venv/bin/python -m pytest tests -q
node --test tests/replay_controls.test.cjs
```

The corpus embedding build reuses a valid existing index and caches completed build batches for resumability. Novel query embeddings require the existing `OPENAI_API_KEY`; no separate vector-service key is needed. The optional `--queries` step batches the benchmark's query embeddings into the local cache. Its latency and token usage are recorded in `knowledge/eps/embeddings/benchmark_query_build.json`.

Reported evaluator latencies use cached query embeddings and include implementation-specific index initialization/caching differences. They exclude the latency of creating a novel query embedding and should not be interpreted as a general end-user speed comparison.

In the dashboard's Knowledge library, choose a retrieval mode to compare the same query manually. That selector affects library searches only; investigations use the configured default or the environment override. The Evaluation page shows the measured comparison and per-query rankings. Restart the Python server after updating code or `.env`.

OpenAI API reference: https://developers.openai.com/api/docs/guides/embeddings
