# Current verification record

This record separates the current software checks from versioned experiment artifacts. Earlier chronological notes are preserved in [VERIFICATION_HISTORY.md](VERIFICATION_HISTORY.md). Commands use the pinned Python 3.13 environment; credentials are local and are not part of the reports.

## Current application checks

| Check | Recorded outcome | Scope |
|---|---|---|
| `python -m pytest tests -q` | **49 passed** | Original workflow plus EPS, observability and embedding/retrieval tests |
| `node --test tests/replay_controls.test.cjs` | **6 passed** | Shipped browser logic with a fake API/clock |
| JavaScript syntax and DOM IDs | Passed; **48 referenced IDs** present | Source-level UI checks |
| Local HTTP API | Passed | Homepage/assets, configuration, recording/procedure/results endpoints, three retrieval modes and invalid-mode handling |
| Detector/index/source checksums | Passed | Artifact integrity and frozen benchmark identities |
| Secret-value checks | Passed | Credentials excluded from source, reports and browser assets; `.env` ignored |

Python tests cover actual ML invocation in prefix replay, raw-sensor cleaning, future-reading independence, hidden-label exclusion, no primary-path Aurora detector, operator/stale-state protection, citation/action/target applicability, persistence and API contracts. Embedding tests cover normalization/cache reuse, corrupted dimensions, stale corpus/checksums, chunk-order mismatches, explicit fallback, source provenance and correct retrieval-metric denominators. Tests force offline service defaults; they do not require real keys.

Replay tests check automatic startup, sample-interval requests and state versions, serialized updates, pause during a pending update, investigation/approval freezing, end-of-recording, request failure and hidden-tab behavior. They do not provide interactive browser visual assurance.

The contributed detector/core suite separately recorded **117 passing tests** with:

```bash
PYTHONPATH=eps_guard_v/src .venv/bin/python -m pytest eps_guard_v/tests \
  --ignore=eps_guard_v/tests/test_app.py --ignore=eps_guard_v/tests/test_demo.py \
  -q --import-mode=importlib -o pythonpath=eps_guard_v
```

Its original Streamlit UI and separate demo suite were excluded. Non-failing dependency/deprecation warnings remain.

## Versioned model and workflow evidence

- `models/eps_v2/supplied_reproduction.json` confirms the supplied saved hybrid's aggregate results reproduced: **94.0% recall, 99.7% event precision and 2.4% benign-run alarm rate**. The new past-only-load model retained those hybrid batch figures. Original models/reports were not overwritten.
- `models/eps_v2/manifest.json` binds model/library version, source workbook hashes and recording split. Twenty clean training recordings and fourteen test backgrounds are disjoint; they are not independent held-out satellites.
- `reports/eps_integration.json` records the frozen first-alert probe: 26 requested configurations, 25 placeable cases, nineteen faults, four benign cases and two missing-evidence cases. Correct-type fault recall is **16/19**, first-alert diagnosis **17/25**, benign alarms **1/4**. Four approved cases were mitigated and seven recovered in the idealized simulation.
- Those workflow results predate semantic retrieval as default. Their misses remain visible, and they are not a new end-to-end measurement of retrieval v3.

See [EVALUATION.md](EVALUATION.md) for scoring conventions, confirmation/delay allowances and denominator limits.

## Retrieval v3 and current integration

The corpus has **19 documents, 661 NASA PDF pages and 2,138 chunks**. The frozen 52-query comparison has seventeen development and thirty-five held-out wording queries. Semantic retrieval won the development objective. Test hit@6 is **32/35**, versus **24/35** for BM25 + TF-IDF and **30/35** for BM25 + embeddings. All 52 old lexical rankings were checked against the preserved implementation.

The benchmark is team-authored and incompletely judged. Source-passage hit@6 is only 2/4 for semantic retrieval in the test subset. It does not establish numerical faithfulness, answer correctness or agent advantage. Detailed rankings, misses and selection protocol are in `reports/retrieval_comparison_v3.json` and [RETRIEVAL_COMPARISON.md](RETRIEVAL_COMPARISON.md).

The selected index contains 1,536-dimensional `text-embedding-3-small` vectors, binds source IDs/checksums, and uses exact local cosine search. An unavailable index/provider returns an explicitly labeled lexical fallback in production. Strict evaluation never substitutes a fallback. Offline evaluation's tracing opt-out is respected even if personal `.env` enables LangSmith.

The current semantic smoke in `reports/retrieval_integration_v3.json` recorded three policy-valid final plans:

| Mode / case | Observed outcome |
|---|---|
| Deterministic / dead panel | Specific candidate, approvable plan, simulated mitigation after approval |
| OpenAI RAG / dead panel | Specific candidate and cited valid plan, with escalation |
| Deep Agents / missing evidence | Unknown, no action and escalation |

This verifies integration, not an improvement in end-to-end action choice. Current library searches expose all three retrieval modes; changing that selector does not alter the investigation's configured default.

## Earlier OpenAI smoke evidence

`reports/eps_live_trials.json` contains six pre-v3-retrieval OpenAI trials. All six final plans matched the intended diagnosis/abstention category and passed policy. Three approvable saved plans were independently replayed and approved on identical fresh prefixes, producing two panel-mitigation acknowledgements and one idealized battery recovery. The `approved_replay` field explains that protocol.

The initial citation failures and intermediate conservative proposals remain in `eps_live_trials_initial.json` and `eps_live_trials_pre_sop.json`. These development checks are not an unbiased agent benchmark, and previous live answers are not reused as claims about a new retriever/prompt.

## LangSmith and operational boundaries

`reports/langsmith_verification.json` records deterministic and OpenAI RAG runs uploaded and read back from LangSmith. Retrieval/tool/model nesting and the explicit root payload boundary were checked. A fresh verification process can load new `.env` fields while an older website process still has tracing disabled; restart that server and inspect its own `/api/health` response.

Source PDF pages were rendered and visually checked. Interactive browser/responsive QA remains unavailable through the supported browser connection. Docker configuration is supplied, but its image build is unverified because the local daemon was unavailable. No hosted live EPS backend was published; the separate static explorer remains the earlier recorded Aurora experiment.

All response effects are simulated. Panel derating acknowledges persistent faulty readings. Other supported inserted responses use an idealized decay toward a clean counterfactual, followed by recent detector checks and clear ML flags throughout the final 180 seconds. No physical repair or real command effectiveness is established.
