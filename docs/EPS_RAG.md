> Current default: semantic embeddings, selected on the frozen development comparison. See [RETRIEVAL_COMPARISON.md](RETRIEVAL_COMPARISON.md). The lexical retrieval section below describes the preserved baseline.

# EPS retrieval and grounded investigation

The corpus contains two full NASA PDFs, three contributed engineering notes and fourteen team-authored experiment SOPs. It is intentionally explicit about authority: source documents support engineering reasoning; only the team SOPs define the experiment's allowed actions. NASA-HDBK-1002 is a 2012 draft that has not been approved. BIRDS' actual flight command procedures are not supplied by this corpus.

## Ingestion and provenance

Run `python -m scripts.build_eps_corpus`. It downloads official NASA PDFs once, extracts each PDF page independently with pypdf, and creates approximately 1,100-character chunks with 180-character overlap. Chunking prefers nearby sentence/newline boundaries and never crosses a PDF page. The original files remain cached for verification.

Each source carries its URL, revision, PDF page count and SHA-256 digest. Each chunk carries its document ID, chunk ID, exact text, page index, character offsets and source URL. PDF page numbers are one-based file-page indices; printed page labels may differ. The dashboard opens the cached PDF at the cited file page.

The 458-page NASA State-of-the-Art Small Spacecraft Technology report and 203-page Fault Management Handbook provide 661 source pages. With notes and SOPs, ingestion produced 2,138 chunks. Text extraction can be imperfect for tables, diagrams and multi-column layouts. Representative pages were rendered and visually checked; extracted numeric tables should not be treated as flight limits.

Sources:

- https://www.nasa.gov/wp-content/uploads/2026/05/soa-2026.pdf
- https://www.nasa.gov/wp-content/uploads/2015/04/636372main_nasa-hdbk-1002_draft.pdf
- Contributed notes and catalogue in `eps_guard_v/knowledge/authored` and `eps_guard_v/config/faults.yaml`.

## Retrieval (preserved lexical baseline)

BM25 and word/bigram TF-IDF provide independent rankings, fused by reciprocal rank. Diagnostic queries reduce the influence of numeric product inventories and non-prose material. The returned context includes a real SOP and an engineering-reference passage where relevant, with at most two chunks from any document. Direct SOP-ID queries resolve against actual indexed documents. Uncertainty/missing-data queries prioritize the abstention SOP. Retrieval returns at most ten chunks per call, six by default.

This is local lexical retrieval; it does not claim semantic embeddings or a learned reranker. It needs no external vector service. Numeric threshold values and action permissions live in the reviewed experiment catalogue, not in inferred NASA product tables.

## Citation contract and safety

`procedure_ids` name retrieved team SOPs such as `EPS-PANEL-OPEN-CIRCUIT`. `evidence_ids` name retrieved chunks such as `EPS-PANEL-OPEN-CIRCUIT-C000` or a page-addressed NASA chunk. Detector event IDs are a different namespace and cannot be used as document citations. Tool outputs list both allowable namespaces separately.

The LLM sees telemetry, channel validity, trends, detected events and retrieved text. It does not see the injected scenario name, random seed, ground-truth labels or original clean counterfactual. Source text is treated as untrusted evidence, not instructions. Shell, file access and delegated subagents are disabled in the investigation agent.

A proposal with invalid citations or policy violations is rejected. At most one additional structured OpenAI response can revise it using explicit feedback and the real retrieved context. Both proposals and feedback are logged. Independent validation runs again, and any response preview is checked before approval. Repair does not replace the model's citations silently or bypass a failed policy check.

## Evaluation

`reports/eps_retrieval.json` contains eleven authored development probes with expected SOPs and retrieved chunk IDs. These check SOP coverage, source-page availability and citation wiring. They are not a held-out semantic relevance benchmark and do not establish answer faithfulness. The integration tests additionally reject nonexistent evidence IDs, reference documents used as command authority and actions unsupported by measured target channels.

`reports/eps_live_trials_initial.json` preserves the first live attempts, including citation namespace failures. The current live smoke trials are in `reports/eps_live_trials.json`; each includes the final plan, policy verdict, tool trace and token usage. A small smoke set is not a comprehensive agent benchmark. Source relevance and numerical faithfulness still need expert review, especially when several faults and operational conditions are confusable.

## Retrieval v3 update

The sections above describe the preserved lexical baseline. Embedding-only ranking and BM25-plus-embedding ranking are now also available, with the same source/authority controls. A frozen 52-query comparison selected semantic retrieval on the development split. See [RETRIEVAL_COMPARISON.md](RETRIEVAL_COMPARISON.md) for architecture, metrics, held-out wording results, limitations and reproduction commands. The earlier baseline-only document is preserved in [LEGACY_EPS_RAG.md](LEGACY_EPS_RAG.md).
