# EPS golden development evaluation

Active manifest revision: **v2**. Scoring protocol: `birds-eps-golden-v1`
(the scoring schema name is unchanged; it is not an archived execution).

This evaluates the BIRDS EPS production replay, investigation, policy, approval
and simulated response. It does not import Aurora labels/results. The existing
26 chronological EPS probes remain a separate protocol.

## Active suite

| Mode | Unique cases | Planned executions |
| --- | ---: | --- |
| Rules | 385 | 385 |
| RAG | 385 | 385 |
| Deep Agents | 385 | 385 |
| Total | 385 | 1,155 mode trials |

Evaluation and Test Dashboard expose one **EPS Golden Suite · 385 cases**.
The checksum-bound `eps_golden_development_v2` manifest is the canonical dataset.
Its original 308/77 stage annotations remain provenance; every retained case is
now scheduled in every mode. The two stage files support older saved reports and
deterministic rebuilding, rather than separate choices in the user interface.

All 115 cases with an expected `unknown` diagnosis are excluded: 37 ambiguous,
39 battery-temperature drift and 39 current-gain error cases. This is a dataset
revision, not a display filter. Retained IDs, configurations, stage assignments,
reference labels and measured-prefix hashes are unchanged. IDs have gaps.
`benchmarks/eps_golden_coverage_v2.json` records the exclusion audit and coverage.
Unexpected `unknown` model answers remain scored failures. Normal controls are
included even though their procedure is called `EPS-OPS-UNKNOWN`.

The checksum-bound `eps_golden_development_v2.json` is now the canonical input
for rebuilding the active stage manifests. No removed manifest is required.
The builder validates its checksum, identity and 308/77 stage coverage before
publishing deterministic stage files. It does not regenerate or relabel cases.

Archived suite support, its manifests and old execution/status reports have
been removed from this checkout. Removed manifest names are rejected by the
catalog, evaluation and reporting APIs; they are not available in either UI
selector. Fresh reports belong only to the active manifests and current code.

All labels still await human review. The 78 panel target-evidence review
questions remain unresolved: voltage/current targets are accepted for those
references, but their explicit fault predicates cover voltage. Removing unknown
references does not settle those questions or establish expert label approval.

## Combined suite and error-only retries — December 1, 2026

All 1,155 first-pass trials completed, with 434 QGenie nano rate-limit errors.
Only those errors were retried using mini: 360 Deep Agents cases and 74 RAG
cases. The 721 already completed cases, including 559 passes and 162 ordinary
failed-check results, were not rerun. All 1,589 actual attempts are preserved.

| Mode | Latest selected results | Passed | Failed checks | Unresolved errors |
| --- | ---: | ---: | ---: | ---: |
| Rules | 385 / 385 | 337 | 48 | 0 |
| RAG | 385 / 385 | 263 | 122 | 0 |
| Deep Agents | 385 / 385 | 127 | 258 | 0 |
| Total | 1,155 / 1,155 | 727 | 428 | 0 |

This is a **latest-attempt resolution, not a fresh same-model benchmark**.
First-pass `azure::gpt-5.4-nano` and retry `azure::gpt-5.4-mini` provenance is
visible per selected result. Original execution errors remain in the first-pass
reports and all-attempt accounting; zero unresolved errors does not mean every
historical attempt succeeded. Human label review remains pending.

Evaluation and Test Dashboard now discover the validated retry-resolution file
and display its combined latest-attempt totals. Select the saved `all · resolution`
run to browse all 1,155 results, preserve the mode when opening View Test, and
download the resolved HTML or original JSON. Evaluation also provides a Test
Dashboard button and dashboard links beside saved reports. First-pass reports
remain unchanged and separately browsable; their 434 historical execution errors
are not the unresolved-error count. Saved resolutions remain labeled as mixed-model
results, even if the current provider settings or UI code have since changed.

Dashboard-fix verification: 263 Python tests and 36 JavaScript tests passed.
Read-only live HTTP checks with a simulated DOM verified the selected resolution,
all 1,155 case selectors, mode-specific details, and HTML/JSON downloads. This is
not visual browser QA, and no additional paid evaluation calls were made.

- [Compact submission overview](../reports/eps_golden_submission_overview_v2.html)
- [Resolution JSON](../reports/eps_golden_resolution_8ba26bf06255938934aa0dec_retry1.json)
- [Retry acceptance audit](../reports/eps_golden_retry_acceptance_v2.json)
- [First-pass acceptance audit](../reports/eps_golden_first_pass_acceptance_v2.json)
- [Submission archive](../reports/eps_golden_submission_v2.zip)

## Earlier staged execution — December 1, 2026

All **539/539 mode trials** completed: **352 passed**, **187 failed reference
checks**, and **zero execution errors**. All 77 paired cases were attempted by
all three modes. These are strict-lexical development results, not human-approved
labels or evidence that an agent outperforms the deterministic investigator.

| Stage / mode | Attempted / planned | Passed | Failed checks | Errors | Input / output tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rules-only / Rules | 308 / 308 | 269 | 39 | 0 | 0 / 0 |
| Paired / Rules | 77 / 77 | 68 | 9 | 0 | 0 / 0 |
| Paired / RAG | 77 / 77 | 13 | 64 | 0 | 579,340 / 59,732 |
| Paired / Deep Agents | 77 / 77 | 2 | 75 | 0 | 994,796 / 76,634 |

The paid modes used QGenie `azure::gpt-5.4-mini`, reasoning effort `none`.
Their successful access preflights and token usage are recorded separately from
trial totals. Monetary cost is unavailable. All failed checks remain in the
reports, without modifying labels or investigator behavior to improve scores.

Saved evidence:

- [Results overview (HTML)](../reports/eps_golden_results_v2.html), linking all four standalone HTML and original JSON reports.
- [Acceptance audit (JSON)](../reports/eps_golden_acceptance_v2.json): exact coverage, current fingerprints, all 539 journal claims, row-by-row rescoring, API/download checks and progress consistency.
- [Per-test regression results (JSON)](../reports/eps_golden_regression_v2.json): 219 Astraguard Python tests, 117 detector-core tests and 30 JavaScript tests passed. The separate legacy Streamlit app/demo was excluded; the core tests emitted three deprecation warnings.

All 385 measured prefixes were validated, all retained case definitions were
unchanged, and rebuilding the seven active manifest/coverage files was
byte-for-byte deterministic. Actions and Target were verified in every exported
case. Human review and the 78 panel target-evidence questions remain pending.

## Run locally

Use Python 3.11+ and the locked dependencies. Evaluation workers support Linux
and macOS using `fcntl.flock` and inherited file descriptors. On Apple Silicon,
the checked-in macOS input digest list records 34 locally reproduced prefixes
whose measured evidence checks passed. A listed digest is accepted only for
its exact canonical case ID and original digest. Reports include the actual
observed input digest. The canonical input manifest remains the reference for
other platforms. Compare platform-specific scores as separate runs. Exact replay-prefix
checks still apply on both platforms. If a platform produces a different prefix
hash, offline Rules records an execution error for that case and continues
with the remaining cases. Runs that use paid services require all requested
prefixes to match before submission. Other platforms can browse saved reports.

```bash
# Rebuild stage manifests from the canonical active v2 definitions, offline.
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m scripts.build_eps_golden

# Run/resume all 385 cases in Rules; the other modes remain pending.
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m scripts.evaluate_eps_staged

# Run/resume all 1,155 trials, including paid RAG and Deep Agents.
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m scripts.evaluate_eps_staged --paid --retrieval-method lexical

# Optional bounded parallel cases (1-16 workers; default remains sequential).
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m scripts.evaluate_eps_staged --paid --retrieval-method lexical --workers 16 --executor process

# One case; never promoted to a full-set comparison.
.venv/bin/python -m scripts.evaluate_eps_golden \
  --case-id EPS-GOLD-00005 --mode rules

# Retry execution errors only; preserve passed cases and completed failed checks.
# Model override is explicit and produces separate retry provenance.
EPS_CHAT_MODEL=azure::gpt-5.4-mini OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  .venv/bin/python -m scripts.retry_eps_errors \
  eps_golden_suite_8ba26bf06255938934aa0dec.json --paid --workers 8

OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 sh scripts/run_local.sh
```

With VS Code Remote, forward server port 8000 and open the forwarded address.
Opening the UI only reads data; it never automatically submits evaluations.

## View and download results

The navigation provides **Evaluation**, **Test Dashboard** and **View Test**.
Evaluation shows the current comparison and explicit single-case run controls.
**Run / resume all modes** evaluates all 385 cases in each mode. **Run / resume
all cases in selected mode** evaluates one complete mode. The paid checkbox
authorizes the scope started; all modes include 770 provider-backed evaluations.
Progress shows overall and per-mode coverage, with checkpoints after every case.
Test Dashboard supports saved-run selection, mode/retrieval filters, search,
pagination and pass/failure/error/unattempted counts. View Test opens the exact
selected case, including its expected and observed **Actions** and **Target**.
Reference-only views work before evaluation.

**View report** opens the formatted full report. **Download HTML** saves a
self-contained, offline-readable report with inline styles and expandable case
details. **Download JSON** saves the original report bytes. Downloads from a
selected case still contain its selected saved run, as labeled by the UI.
The browser's download settings or Save As control the local destination.

No-required-target, missing-required-target, missing-result and unknown-diagnosis
labels remain distinct. Missing cost is unavailable, never assumed zero.
Saved reports with changed code/provider fingerprints are labeled historical;
that protects comparisons of future active-suite runs, not removed-suite access.
Expected labels are displayed only when the saved manifest checksum matches.
Single-case, blocked and partial reports are not complete full-set comparisons.
The combined suite has its own identity and original JSON snapshot containing
all three mode reports and frozen expected references. **View whole-suite
report**, **Download whole-suite HTML** and **Download whole-suite JSON** cover
all 1,155 planned executions, including explicit unattempted rows. Test Dashboard
also lists per-mode runs and the earlier stage reports with their original scope.
View Test retains the selected case and mode. Earlier stage results are retained
as history; they do not populate new full-suite execution identities.

## Providers and paid use

Keep credentials in ignored `.env`, never source files or browser fields.
`EPS_CHAT_BASE_URL`, `EPS_CHAT_API_KEY`, `EPS_CHAT_MODEL` and
`EPS_CHAT_REASONING_EFFORT` override chat only; existing OpenAI settings are the
fallback configuration. Embedding configuration/indexes are unchanged.
Use the API gateway base, not a key-management or documentation page. The
gateway must support the Responses API, tools and strict JSON schemas.

Golden evaluation uses the same strict lexical retrieval profile for all modes
by default. Semantic/hybrid runs require explicit paid confirmation and reject
retrieval fallback. Results from different profiles are not mixed.

`--paid` authorizes provider use. Each paid mode performs a small, separately
recorded access preflight before submitting trials. Defaults remain 3,000 output
tokens, 60-second requests, one SDK retry, eight agent model calls, 24 graph
steps and at most one policy revision. No automatic chat-provider fallback or
budget expansion is used. Account/quota failure blocks scheduling, preserving
all completed results and any failed attempted case. Monetary cost may not be
available even when token usage is known.

Parallel execution keeps one suite coordinator and the same durable journal.
The optional process executor uses independently spawned workers to avoid the
CPU bottleneck of threaded telemetry processing and shared native pool state.
Completed rows are checkpointed in canonical case order; already claimed cases
are not submitted again. On an account/quota blocker, no new cases are scheduled
and in-flight cases finish before the blocked snapshot is saved. Deep Agent
tools within a case are serialized to protect shared evidence state. Worker
count is recorded as execution metadata, not a new scoring policy. A different
chat model changes evaluation provenance and creates separately identified
reports; it does not imply an independent quota or guaranteed completion time.

Error-only retries preserve the original suite and save separate `scope=retry`
reports with new attempt identities. Passed cases and reference-check failures
without execution errors are skipped. The retry resolution HTML/JSON shows
which attempt and model supplied each selected result, plus additional attempt
counts and all-attempt token accounting. It is not a fresh same-model benchmark.
Retries use at most eight workers, paced dispatch, and a cooldown after rate
limits. Repeating the command resumes its journaled retry identity without
resubmitting completed or uncertain attempts.

## Evidence, scoring and safety

The 385 cases share fourteen held-out recording backgrounds; they are related
development configurations, not independent spacecraft failures. All modes use
the production causal hybrid detector. “Rules” names its deterministic
investigator, not an ML-free detector.

References derive from injection semantics, measured-prefix predicates and EPS
response policy, not detector/model answers. Every manifest binds data, splits,
model, preprocessing and corpus checksums. Every case binds intervention,
received-prefix checksum, sample count and timestamp. Artifact and requested
case validation precede provider calls. The candidate generator is development
tooling, separate from rebuilding the published suite.

Each trial has a private temporary incident database. The simulated operator
approves only the actual returned plan/version when the service is awaiting
approval; it never reads the expected answer. Production policy, preview and
execution-time checks still apply. Models receive observed evidence, not labels
or hidden clean counterfactuals. Evaluation tracing is disabled.

Checks cover detection, diagnosis, actions, target, forbidden actions,
escalation, SOPs, citations, policy validity and final outcome. End-to-end
success requires every check. Execution errors remain failed attempts.
Correct diagnosis plus escalation does not satisfy a required action/outcome.
`mitigated` is not hardware repair; `recovered`, `not_stabilized`, `monitoring`,
`escalated` and `blocked` remain distinct. Simulated responses do not establish
flight-command effectiveness, and mechanical citation checks are not human
evidence-faithfulness review.

## Saved results and resume

JSON reports are written after every case to
`reports/eps_golden_run_<identity>.json`. The latest progress snapshot is
`reports/eps_golden_progress_v2.json`. The ignored SQLite journal claims a trial
before submission. Compatible completed attempts resume without paid retries.
An interrupted claim becomes an `InterruptedAttempt` error; it is not silently
resubmitted. Use the single-mode CLI's explicit `--new-run` for an intentional
fresh identity. Do not delete an active journal to resume a run.

Combined snapshots are saved after every case to
`reports/eps_golden_suite_<identity>.json`, alongside
`reports/eps_golden_suite_progress_v2.json`. Standalone suite and per-mode HTML
files are saved at mode boundaries and completion; live HTML exports also work
between checkpoints. Resuming a completed compatible suite submits no trial or
access preflight. Single-mode execution contributes to the same suite identity,
leaving the other modes explicitly pending. Interrupted suites recover durable
child-report/journal results under the shared lock and preserve their original
evaluation timestamp. Reporting/download routes remain read-only.

Run identity binds the manifest, case IDs, code, dependencies, retrieval
profile/index, sanitized provider configuration and budgets. A shared lock
prevents overlapping CLI/dashboard workers. Discovery may reconcile abandoned
active-suite jobs under that lock, without changing fingerprints or evaluation
recency. The read-only reporting/export routes do not reconcile or submit work.
Presentation code is outside the evaluation fingerprint.

Current-comparison discovery requires matching artifact/manifest/code/profile
fingerprints and exact case coverage. Matched denominators use the intersection
attempted by all three modes, including errors. Reference failures and execution
errors remain visible rather than being filtered out to improve scores.

## API

- `GET /api/golden/cases` (defaults to the combined suite)
- `GET /api/golden/reports` (defaults to the combined suite)
- `GET /api/golden/reports/{filename}`
- `POST /api/golden/evaluations` with manifest, optional case_id, mode,
  retrieval_method and paid_confirmed
  (omit case_id for full coverage; mode `all` runs all three modes)
- `GET /api/golden/evaluations/{evaluation_id}`
- `GET /api/golden/reporting/runs?manifest=eps_golden_development_v2`
- `GET /api/golden/reporting/runs/{filename}`
- `GET /api/golden/reporting/runs/{filename}/cases/{case_id}`
- `GET /api/golden/reporting/runs/{filename}/html?download=true`
- `GET /api/golden/reporting/runs/{filename}/json`
- `GET /api/golden/reporting/tests/{manifest}/{case_id}`
- `GET /api/golden/reporting/suites/{filename}`
- `GET /api/golden/reporting/suites/{filename}/cases/{case_id}?mode=rag`
- `GET /api/golden/reporting/suites/{filename}/html?download=true`
- `GET /api/golden/reporting/suites/{filename}/json`

Names/filenames are allowlisted. Arbitrary paths and unrelated protocols are
rejected. Keep the loopback deployment boundary; this feature does not add a
public listener, change authentication, retrain models or push remote code.
