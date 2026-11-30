# Evaluation protocols and result boundaries

The current application is BIRDS EPS v2 with retrieval v3. There are separate detector, chronological-workflow, retrieval and agent experiments. Their denominators and meanings differ; none substitutes for another. Earlier Aurora/SMAP/MSL protocols remain in [LEGACY_EVALUATION.md](LEGACY_EVALUATION.md).

## 1. BIRDS batch detector benchmark

Four public workbooks contain 50 recording sheets. The supplied clean-pool split has twenty training recordings and fourteen disjoint test backgrounds. The held-out test backgrounds are from TSURU; this is not unseen-satellite validation. The supplied RAAVANA/UGUISU fault checks use weak/catalogue labels rather than a comprehensive independently annotated fault dataset.

The detector compares engineering rules, Isolation Forest, PCA reconstruction error and learned virtual sensors. Eighteen gradient-boosted regressors predict channels using features that exclude their own target. Grouped out-of-fold clean residuals calibrate channel scales. Calibration quantile and minimum event duration are selected using training injections, not test labels. Rules and the operational ML path both see the received measurements.

The supplied benchmark creates 266 fault runs and 42 benign runs on test recordings. Fault labels are controlled injections, not 266 real on-orbit failures. Repeated runs share source recordings. The new model uses a past-only battery-load feature; the original batch behavior and saved artifacts remain preserved.

| Detector / mode | Recall | Event precision | Benign runs alarmed |
|---|---:|---:|---:|
| Engineering rules | 92.1% | 100% | 0% |
| Supplied virtual-sensor hybrid | 94.0% | 99.7% | 2.4% |
| Retrained past-only-load virtual-sensor hybrid | 94.0% | 99.7% | 2.4% |
| Retrained virtual sensor alone | 74.1% | 97.0% | 16.7% |

The benchmark's event scorer permits a twenty-minute lag allowance for window rules. Event precision counts matched faults and supporting symptom events as correct. Attribution is measured among detected faults. These choices matter when comparing with other papers or sample-level anomaly metrics. There is no claim that a 94% detector-recall result proves 94% diagnosis or recovery success.

Evidence: `models/eps_v2/comparison.csv`, `supplied_reproduction.json`, `scenario_recall.csv`, `tuning.csv`, `manifest.json`; original artifacts under `eps_guard_v/data/processed/ml/`.

## 2. Chronological workflow probes

`benchmarks/eps_replay_v2.json` freezes 26 configurations across two held-out recordings. Prefixes begin at 300 recorded seconds and advance in 300-second steps. Detection stops at the first confirmed alert or recording end, then a deterministic investigation runs on that prefix. This differs from the website's finer automatic playback cadence.

The generator knows injected truth; detector/investigator tools receive observed measurements only. The response environment can use known intervention dynamics and its clean counterfactual, so a successful simulated response preview is not independent physical evidence about real commands.

One extended-eclipse injection did not fit its recording and is explicitly unevaluated. The remaining 25 cases contain nineteen faults, four benign disturbances/controls and two missing-evidence challenges.

- Correct-type chronological fault recall: **16/19**.
- First-alert deterministic diagnosis accuracy: **17/25**.
- Benign recordings with an alarm: **1/4**.
- Final deterministic plans passing policy: **25/25**, not a safety guarantee.
- Simulated approved outcomes: **four mitigations and seven recoveries**; other cases monitor or escalate.

For faults, a detection requires an accepted type and an alarm at/after the injected onset. A generic early alert may correctly prompt escalation yet fail the specific diagnosis metric. Every miss and unavailable injection remains in `reports/eps_integration.json`.

Approval requires a valid current plan, independently validated evidence/SOP applicability and a compatible response preview. The evaluation operator is simulated. Recovery requires no active recent confirmed events and clear ML point flags over the final 180 seconds. Hardware mitigation acknowledges lost capacity without asserting a repaired panel or vanished fault readings.

These saved workflow results describe the experiment when recorded, before the semantic retriever became default. They have not been rebranded as a new full workflow benchmark under retrieval v3. The latest semantic integration smoke is separate.

## 3. Retrieval comparison

`benchmarks/retrieval_v3.json` binds a fixed corpus fingerprint and 52 queries written before retrieval results: seventeen development queries and thirty-five held-out wording queries. The comparison includes literal descriptions, paraphrases, confusable cases, missing/benign evidence and six source-passage questions overall.

SOP queries judge parent-document relevance, deduplicating repeated chunks of a document. Reference queries judge explicitly identified supporting chunks with page/excerpt labels. All methods retain the same exact-SOP lookup, abstention routing and source-diversity controls. The selected default maximizes development mean nDCG@6, then Recall@6 and MRR@6, with a predeclared tie order. Test wording is reported without tuning.

| Method | Dev nDCG@6 | Test nDCG@6 | Test hit@6 |
|---|---:|---:|---:|
| BM25 + TF-IDF | 0.789 | 0.624 | 24/35 |
| Semantic embeddings | **0.815** | **0.782** | **32/35** |
| BM25 + embeddings | 0.785 | 0.762 | 30/35 |

Hit@6 means at least one labeled-relevant result in the returned context. Recall measures coverage of all labeled relevant results. nDCG rewards earlier graded relevance; MRR measures the first relevant rank. These metrics are not answer faithfulness or action correctness.

Labels are team-authored and incomplete, query wordings share documents, and the test split holds out wording rather than mechanisms or corpus sources. Semantic source-passage hit@6 is only 2/4 in the test subset. Keep those misses visible rather than interpreting the overall number as general engineering-document understanding.

Evaluator timings use cached query embeddings, include implementation-specific initialization/caching differences, and exclude novel-query provider latency. Build/query token counts are recorded separately. Do not present these cached timings as an unbiased end-user speed comparison. See [RETRIEVAL_COMPARISON.md](RETRIEVAL_COMPARISON.md).

## 4. Investigator variants and smoke results

| Mode | Behavior |
|---|---|
| `rules` | Explicit deterministic logic with actual retrieval; no LLM |
| `rag` | Fixed observed context and retrieved chunks sent to OpenAI for structured output; at most one explicit policy-feedback revision |
| `deepagents` | Model-selected observed-evidence/retrieval/preview tools within an eight-model-call, 24-graph-step budget; at most one final structured revision |

The provider permits a bounded retry. All variants use the independent policy and operator gate. No variant has a tool to approve or execute its own plan.

The earlier six live trials in `reports/eps_live_trials.json` use the pre-v3 retrieval context. All six final plans passed policy; three approvable saved plans were replayed and approved on identical fresh prefixes. Initial citation failures and intermediate conservative plans are preserved in separate files. These are development smoke checks, not an unbiased held-out agent-performance study.

The latest semantic integration smoke in `reports/retrieval_integration_v3.json` contains:

- Deterministic dead-panel investigation: correct candidate, valid plan, simulated mitigation after approval.
- OpenAI RAG dead-panel investigation: correct candidate and valid cited plan, with escalation.
- Deep Agents missing-evidence investigation: unknown, no action and escalation.

A correct diagnosis plus escalation is not a completed actionable recovery. These traces establish integration and source/policy checks; they do not establish that semantic retrieval improves end-to-end action selection or that an agent beats rules.

## 5. EPS golden development protocol

`birds-eps-golden-v1` adds 400 Rules-only plus 100 disjoint paired development
configurations. It is separate from the chronological 26-case EPS probe set and
does not inherit Aurora cases or results. Received evidence, explicit references,
production approval and actual final response state determine end-to-end success.
Human label review remains pending. See [EPS_GOLDEN.md](EPS_GOLDEN.md) for the
frozen dataset, current reports, resume semantics and paid-service gates.

The frozen-code evaluation completed on November 30, 2026 UTC (December 1 local).
Rules passed 299/400 and 75/100 on the two stages. Authorized QGenie runs using
`azure::gpt-5.4-mini` with reasoning `none` completed paired RAG 20/100 and Deep
Agents 23/100. All 700 mode trials completed with zero execution errors and
matched three-mode coverage is 100/100. All 283 reference-check failures remain
in the denominator. All modes used the same strict lexical retrieval profile;
this does not establish performance under semantic/hybrid retrieval. The
automated audit reviewed 500 labels (78 review questions), but human label and
answer-faithfulness approval remain pending.

## 6. Software and operational verification

`tests/` checks causal input boundaries, actual ML invocation, source/target applicability, hidden-label exclusion, citation validation, stale/replayed approval, persistence, API behavior, tracing payloads and embedding/cache integrity. Offline fixtures prevent tests from exporting traces or requiring service keys.

The six JavaScript replay tests use the shipped UI with a fake API/clock to check request serialization, pause during an in-flight update, investigation/approval freezing, end-of-recording, request errors and tab visibility. Thirteen additional golden-control tests cover explicit paid confirmation, profile-specific result selection, stale asynchronous responses and report/error rendering. The November 30, 2026 integration run passed all 193 Python and 19 JavaScript tests. They do not replace interactive browser visual QA. HTTP checks and JavaScript syntax/DOM checks passed; the supported browser connection and Docker daemon were unavailable for the corresponding visual/image-build checks.

For exact commands and verification history, see [EPS_VALIDATION.md](EPS_VALIDATION.md). For the timed presentation and claims to defend, see [PRESENTATION_GUIDE.md](PRESENTATION_GUIDE.md).
