# EPS v2 verification record

Verified locally on the project Python 3.13 environment with the committed dependency lock. API keys are loaded from the local environment and are not included in these artifacts.

## Primary application and preserved baseline

`python -m pytest tests -q`: **35 passed**. These include the original Aurora workflow tests plus EPS integration tests for real workbook separation, model availability, future-reading independence, prefix-only raw-data cleaning, actual ML invocation in replay, hidden-label exclusion, no Aurora detector dependency in the primary path, approval/replay protection, real-recording advisory mode, missing-data abstention, rejection, citation authority and API routes.

The contributed detector/core suite was run with:

```bash
PYTHONPATH=eps_guard_v/src .venv/bin/python -m pytest eps_guard_v/tests \
  --ignore=eps_guard_v/tests/test_app.py --ignore=eps_guard_v/tests/test_demo.py \
  -q --import-mode=importlib -o pythonpath=eps_guard_v
```

**117 passed**. The original Streamlit application and its separate demo suite are not the primary application and were excluded from this run. Non-failing dependency/deprecation warnings remain.

## Detector evidence

`python -m scripts.prepare_eps` re-scored the contributed saved virtual model. Recall, event precision and benign-run alarm rate matched the supplied results exactly: **94.0%, 99.7%, 2.4%**. It then fitted new causal-load-feature models and retained all three detector comparisons. New hybrid figures matched those same aggregate values. The original model and reports were not overwritten.

The deployment manifest records scikit-learn version, source workbook checksums, the disjoint train/test recording split and the saved-model checksum. Raw workbook checksums were checked after integration.

## Chronological workflow probes

`python -m scripts.evaluate_eps` evaluated the frozen 26-case integration set. One extended-eclipse injection did not fit its selected recording and is explicitly reported as unevaluated. The other **25 cases** include **19 injected faults**, four benign controls/disturbances and two missing-evidence challenges.

- Correct-type chronological fault recall: **16/19 (84.2%)**.
- First-alert deterministic diagnosis accuracy: **17/25 (68.0%)**.
- One of four benign runs raised an alarm.
- All 25 final deterministic proposals passed the independent policy; this is not a safety guarantee.
- Approved responses produced four mitigation acknowledgements and seven simulated recoveries. Other cases monitored or escalated.

This intentionally stops at the first confirmed alert. Some early generic anomalies precede enough evidence for a specific fault diagnosis; subtle sensor/battery faults remain difficult. It is a two-recording integration probe, not a broad statistical estimate or a replacement for the larger batch benchmark. All failures remain in `reports/eps_integration.json`.

Recovery verification checks active recent rule/ML events and requires ML point flags to stay clear throughout the final 180 seconds. Hardware mitigation does not require or claim disappearance of faulty readings.

## Retrieval and live OpenAI checks

The corpus has **19 documents, 661 NASA PDF pages and 2,138 chunks**. All eleven authored development queries retrieved their expected SOP in the top six. This checks routing and coverage; it does not establish expert relevance or numerical faithfulness.

The latest six genuine OpenAI smoke trials cover open-circuit, undervoltage and missing evidence in both fixed-context RAG and Deep Agents modes. All six returned the intended diagnosis/abstention category and passed final independent policy checks. RAG proposed approvable responses for both fault cases. Deep Agents proposed an approvable panel mitigation and escalated the undervoltage case. Both modes escalated missing data.

The three approvable saved OpenAI plans were replayed on identical fresh recording prefixes, independently validated, and approved by a simulated evaluation operator. They produced two panel-mitigation acknowledgements and one simulated battery recovery. `approved_replay` in `reports/eps_live_trials.json` records that protocol explicitly. No new LLM answer was substituted during replay.

The initial citation failures are retained in `eps_live_trials_initial.json`; the intermediate conservative proposals are in `eps_live_trials_pre_sop.json`. Final traces show any explicit one-step policy revision. This small development smoke set is not an unbiased agent performance benchmark.

## Website and packaging

- The served homepage, JavaScript, stylesheet, health endpoint, recording catalogue, procedure library, results and knowledge search returned HTTP 200.
- An actual HTTP create → investigate request reached `awaiting_approval` with a panel-open-circuit plan.
- JavaScript syntax passed Node's `--check`; all 44 statically referenced DOM IDs were present.
- Representative NASA PDF pages were rendered and visually inspected; file-page citations link to the cached originals.
- The supported interactive browser connection was unavailable, so browser interaction and responsive visual QA could not be completed.
- Docker configuration was updated, but the Docker daemon was unavailable; no image build is claimed.
- Secret scanning passed, `.env` remains excluded, and no credentials were printed or placed in the browser bundle.

The private hosted explorer remains the earlier recorded Aurora experiment. This work updates the local Python website; it does not publish a hosted EPS backend.

## Continuous replay controls

The primary dashboard now advances automatically at the source sampling interval, with a scrolling twenty-minute chart and Pause/Resume controls. The initial thirty-minute observation window is unchanged. Requests are serialized; playback pauses before investigation, stays paused for operator approval, stops at the recording end or after a request failure, and pauses when the tab is hidden. Returning to the tab does not silently catch up.

`node --test tests/replay_controls.test.cjs`: **6 passed** using the shipped UI with a fake API and clock, checking state versions, request serialization, in-flight pause, investigation/approval freezing, end-of-recording, failure and tab visibility. `python -m pytest tests/test_eps_workflow.py -q`: **17 passed**, including ten-second API advances and plan invalidation. JavaScript syntax and DOM-reference checks passed. Interactive browser QA remains unavailable. Restart the Python server to load the smaller advance-step validation limit.

## Retrieval v3 comparison and integration

The original lexical code and eleven-query report are preserved. A checksummed 52-query development benchmark was frozen before retrieval results, with 17 development and 35 held-out wording queries. Semantic retrieval was selected by development nDCG@6, with test hit@6 of 32/35, compared with 24/35 for the old lexical retriever and 30/35 for BM25 plus embeddings. The detailed report retains every query, ranking and miss. These are team-authored, incomplete relevance judgments and do not establish answer faithfulness.

The index contains 2,138 OpenAI `text-embedding-3-small` vectors of 1,536 dimensions. Corpus and vector checksums, chunk ordering and dimensions are validated. Query embeddings are cached locally. Tests cover cache reuse/corruption, stale indexes, chunk-order mismatches, explicit fallback, semantic ranking, retained provenance, and document-vs-passage scoring. An explicit outer tracing opt-out now correctly suppresses nested custom spans during offline evaluations.

A separate live integration smoke in `reports/retrieval_integration_v3.json` used the selected semantic mode throughout. The deterministic dead-panel case produced an approvable mitigation and completed simulated approval. OpenAI RAG diagnosed the dead panel but escalated rather than proposing an action; Deep Agents correctly abstained on missing evidence. All three final proposals passed policy validation. This confirms integration, not an end-to-end improvement claim. The earlier live-agent results remain preserved as earlier experiments.

The Knowledge library now allows manual comparison of retrieval modes; this selector does not override the investigation default. The Evaluation page displays development and held-out wording metrics. Novel query embedding requests use the existing OpenAI key; lexical fallback is explicitly labeled if unavailable.

Retrieval v3 final checks: **49 Python tests passed** and **6 replay-control JavaScript tests passed**. All three retrieval modes, the selected default, comparison results and invalid-method handling were also checked through the local HTTP API. JavaScript syntax and 48 DOM references passed checks. Interactive browser QA remains unavailable.
