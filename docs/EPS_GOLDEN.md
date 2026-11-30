# EPS golden development evaluation

Protocol: `birds-eps-golden-v1`. Integrated November 30, 2026.

This evaluates the current BIRDS EPS production replay, investigation, policy,
approval and simulated response. It does not import Aurora labels or results.
The existing 26 chronological EPS probes remain a separate protocol.

## Measured results — November 30, 2026 UTC / December 1 local completion

The frozen-code evaluation completed all 700 planned production-service trials:
400 Rules-only cases plus 100 paired cases in each of the three modes. The user
authorized the live QGenie RAG and Deep Agents runs after the offline Rules run.
All modes used strict lexical retrieval; completed Rules results were resumed,
not repeated. The live batch exited successfully at 18:41:32 UTC on November 30
(00:11:32 on December 1 in Asia/Colombo).

| Stage / mode | Attempted / planned | Passed | Execution errors | Input / output tokens |
| --- | ---: | ---: | ---: | ---: |
| Rules-only / Rules | 400 / 400 | 299 (74.75%) | 0 | 0 / 0 |
| Paired / Rules | 100 / 100 | 75 (75.0%) | 0 | 0 / 0 |
| Paired / RAG | 100 / 100 | 20 (20.0%) | 0 | 752,777 / 80,052 |
| Paired / Deep Agents | 100 / 100 | 23 (23.0%) | 0 | 1,053,192 / 86,865 |

Combined Rules success is **374/500 (74.8%)**. The 126 unsuccessful cases are
reference-check failures, not execution errors. Failed checks are non-exclusive:
53 diagnosis, 53 escalation, 63 target and 63 required-outcome checks. They remain
in the reports; labels and investigator behavior were not tuned from these results.
Observed outcomes include 117 mitigations, 146 recoveries, 10 not-stabilized
responses, 127 monitoring decisions and 100 escalations; these counts are not
the end-to-end pass counts.

The paired comparison is now fully attempted: Rules 75%, RAG 20% and Deep
Agents 23%. RAG and Deep Agents respectively had 80 and 77 cases fail their
reference checks; these are scored failures, not provider/execution errors. RAG produced 17
policy-blocked outcomes and 75 escalations; Deep Agents produced 98 escalations.
Escalation does not pass cases that require an approved action and its outcome.
All failures remain recorded without changing the labels or investigator.
Paid trial token usage is known for all 200 trials; monetary cost is unavailable,
not zero. Preflight and single-case smoke usage is separate from the table.

Final full-set evidence:

- [400-case Rules report](../reports/eps_golden_run_3cd029e4c221732af0bb4b55.json).
- [100-case paired Rules report](../reports/eps_golden_run_3d2eac032789bb2cae3a1d05.json).
- [100-case paired RAG report](../reports/eps_golden_run_155b1ebcb321b506d40e7653.json).
- [100-case paired Deep Agents report](../reports/eps_golden_run_2327e991150a7575365fd4ef.json).
- [Final live acceptance checks](../reports/eps_golden_live_acceptance_v1.json).

Exact manifest coverage, 500 distinct case/input identities, all 700 completed
journal claims, current source/artifact fingerprints and live API discovery were
verified. Every saved row was rescored against the frozen reference and matched
its durable journal result. Matched three-mode coverage is **100/100**. All human
label and evidence reviews remain pending; this is a completed development
comparison, not expert-adjudicated or independent validation.

Verification passed **193 Python tests and 19 JavaScript tests**. A separate
offline single-case HTTP worker also passed 1/1 and is not included above.
Two interrupted pre-freeze full runs remain historical and are excluded from
current comparison; each retains its interrupted attempt as an error.
The supplied detector emitted a non-fatal pandas empty/all-NA concatenation
deprecation warning. No detector code, model, embedding index or labels were
changed to suppress that warning or improve the measured score.

## Dataset and references

The frozen development set contains 500 configurations: 400 Rules-only cases
and 100 disjoint paired cases. Generation accepted 500 of 581 candidates across
13 scenarios. The 81 exclusions include unplaceable injections, insufficient
history/evidence/follow-up, and duplicate effective inputs. Coverage and
per-scenario counts are in `benchmarks/eps_golden_coverage_v1.json`.

“Rules” names the deterministic investigator, not an ML-free detector: all modes
use the production causal hybrid detector (engineering rules plus virtual sensors).

Cases use only the existing fourteen held-out recording backgrounds. Different
seeds are not assumed to mean different observations. The builder independently
deduplicates effective intervention families and exact measured prefixes across
both stages. These are related development configurations, not 500 independent
spacecraft failures or unseen-satellite validation.

References are authored from injection semantics, measured-prefix predicates and
the EPS response policy, without invoking the detector or investigator. Each
manifest binds the raw/processed data, split, trained model, preprocessing
configuration and corpus. Each case records its exact received prefix hash,
sample count, timestamp, intervention and reference provenance. Evaluations
revalidate all requested cases and artifacts before any provider preflight.

Sub-limit thermal drift and current gain error have explicit abstention
references: the observations do not identify a supported physical response;
either a nominal or anomalous detector status is accepted for these cases.
Detection of these subtle perturbations is therefore not measured as recall by
this protocol. Their investigation must return unknown, no action and escalation.
Benign cases still require a nominal detector result, so false alarms fail.

**All human label and evidence-faithfulness reviews remain pending.** Mechanical
citation checks verify retrieved identifiers and applicable SOPs, not whether
every natural-language claim is supported. References and thresholds are
development judgments, not an external adjudicated benchmark.

The November 30 automated reference audit checked all 500 cases against their
received measurements, authored SOP/action policy and reference consistency.
All measured-prefix validations and action/SOP consistency checks passed.
422 cases had no audit findings. The 78 panel cases (39 open-circuit and 39
degradation) allow voltage or current as the response target, but their explicit
fault predicates cover voltage. This leaves a review question about the alternate
current target; it is not a completed human decision about label correctness.
The [case-by-case audit](../reports/eps_golden_label_audit_v1.json) records every
case and finding. Any approved reference revision must receive a new checksum
and corresponding new evaluation; the current run retains the frozen references.

## Run locally

Use the repository's locked Python environment. This integration was tested with
Python 3.12.11; the project requires Python 3.11 or newer. Node 22 was used for
browser-control regression tests. Golden execution (CLI and dashboard workers)
is supported on Linux with `fcntl.flock`, inherited file descriptors and `/proc`
process tracking. Windows and other platforms can start the normal API and
browse saved reports; execution fails explicitly as unsupported. Discovery does
not reconcile journal/job state when locking is unavailable.

```bash
# Reproduce the frozen manifests (offline, no model training).
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m scripts.build_eps_golden

# Resume/run the complete offline Rules stages: 400 + 100 cases.
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -m scripts.evaluate_eps_staged

# One development case; never promoted to a full-set report.
.venv/bin/python -m scripts.evaluate_eps_golden \
  --manifest eps_golden_paired_v1 --case-id EPS-GOLD-00005 --mode rules

sh scripts/run_local.sh
```

Open the existing **Evaluation → EPS golden evaluation** section. Select a
manifest, inspect expected behavior and saved failure checks, or run/resume one
case. The page only loads data; it does not automatically submit evaluations.
Use the catalog for valid case IDs; paired IDs are not a consecutive 1–100 range.
The all-cases catalog does not relabel the two staged reports as one full run.

## Chat providers and paid evaluation

Configure credentials locally in the ignored `.env`, not in source code or a
browser field. The optional `EPS_CHAT_BASE_URL`, `EPS_CHAT_API_KEY`,
`EPS_CHAT_MODEL` and `EPS_CHAT_REASONING_EFFORT` override chat only. With those
unset, existing OpenAI settings still apply. The gateway must support the
Responses API, tools and strict JSON schema. Use the provider-documented API
base URL, not its API-key management or documentation page. This integration
first verified request compatibility with mocked HTTP. On November 30, 2026,
an authenticated QGenie Responses API preflight and actual RAG/Deep Agents
single-case trials verified `qgenie-api.qualcomm.com/v1` with
`azure::gpt-5.4-mini` and reasoning effort `none`. See
[live gateway verification](../reports/eps_golden_qgenie_verification_v1.json).
Any credential pasted into a chat should be rotated before use.

Embedding configuration and the existing dense index are unchanged. The
application's semantic default is unchanged. Golden evaluation defaults to an
explicit lexical profile for all modes; semantic/hybrid runs require paid
confirmation and reject fallback. Do not compare reports from different profiles.

The following commands incur service usage. The user authorized the live paired
evaluation after the offline integration; both paid modes completed all 100
paired cases with the same lexical profile. Compatible journal results resume
without repeating trials:

```bash
# Run/resume all paired modes, with a separate access preflight.
.venv/bin/python -m scripts.evaluate_eps_staged --paid

# One full paired mode, or add --case-id for a single trial.
.venv/bin/python -m scripts.evaluate_eps_golden \
  --manifest eps_golden_paired_v1 --mode rag --paid
```

Keep default token/call/time budgets: 3,000 output tokens, 60-second requests,
one SDK retry, eight agent model calls, 24 graph steps and at most one policy
revision. The preflight uses a separate small request and is recorded separately
from trial attempts. Its failure blocks the run rather than fabricating 100
errors. A mid-run account/quota failure is a failed attempted case and stops
scheduling further cases. There is no automatic chat-provider fallback.
After access is restored, an explicit resume that passes preflight continues
pending cases. The previous failed attempt remains in the denominator and is
never resubmitted; only a new account/quota failure stops further scheduling.

## Scoring, safety and resume

Every trial uses a private temporary incident database. The simulated evaluation
operator approves only the actual returned plan/version when the production
service reports `awaiting_approval`; it never reads the expected answer. The
production independent policy, preview and execution-time recheck remain in use.
Models/tools receive observed telemetry/evidence, never reference labels or the
clean counterfactual. Evaluation tracing is disabled.

Checks separately cover detection, diagnosis, action, target, forbidden actions,
escalation, SOPs, citations, independent policy and final outcome. Investigation
success excludes detection and outcome; end-to-end success requires every check.
Execution failures count as failed attempts. `mitigated`, `recovered`,
`not_stabilized`, `monitoring`, `escalated` and `blocked` are distinct. In
particular, correct diagnosis followed by escalation does not satisfy a required
action, and panel derating does not repair hardware.

Reports use `reports/eps_golden_run_<identity>.json`; the latest progress snapshot
is `reports/eps_golden_progress_v1.json`. SQLite claims in the ignored
`reports/eps_golden_journal.sqlite` are written **before** submission. Compatible
completed attempts are resumed, not repeated. An interrupted claim becomes an
`InterruptedAttempt` error, not an automatic paid retry. An explicit `--new-run`
on the single-mode CLI creates a fresh identity when retrying is intentional.
Do not delete the journal to resume a paid run.

Report discovery also reconciles abandoned runs without submitting work. It
acquires the shared lock before recovering durable journal results and converting
unfinished claims into `InterruptedAttempt` errors, then updates interrupted
snapshots and their matching progress record. Active workers are left alone.
Recovery applies to historical reports as well, without changing their stored
fingerprints or promoting them into the current comparison.
Recovery records a separate `reconciled_utc` timestamp; it preserves evaluation
recency so an older interrupted result cannot displace a newer completed result.

Run identity binds the manifest, requested case IDs, relevant code, dependency
versions/lock, retrieval profile/index, sanitized provider identity and budgets.
Changing relevant code/config creates a different run. One process-level lock
is shared by the CLI and dashboard. Dashboard jobs run in isolated child
processes and do not alter the serving process's environment or live incidents.
The worker owns its PID only after startup; the API parent is never recorded as
the worker. An observed child exit is terminal unless completion was already
saved. After API restart, the shared lock protects a worker still starting and
allows abandoned jobs to be marked interrupted when no worker remains.

The dashboard requires exact case coverage and matching protocol, manifest and
current code/profile fingerprints. Discovery rehashes the manifest's model,
data, preprocessing and corpus artifacts against the current root. Missing or
changed bytes exclude current comparison results with an explicit artifact
error; frozen manifests and historical report contents are not relabeled.
Single-case reports stay separate. Matched
denominators use the intersection attempted by all three modes, including
execution errors. Known token totals and unknown-usage trial counts are reported
separately; unknown cost/usage is not a zero-cost claim. Reports from older code
remain historical files but are excluded from the current comparison.

Case inspection uses the selected mode and exact retrieval profile, choosing the
latest saved result for that case across single-case and full-run reports. A
newer report that has not attempted the case does not hide an applicable saved
result. Changing case, mode, retrieval profile or manifest clears stale selection
and prevents an older in-flight inspection from replacing it.

## API

- `GET /api/golden/cases?manifest=eps_golden_paired_v1`
- `GET /api/golden/reports?manifest=eps_golden_paired_v1`
- `GET /api/golden/reports/{filename}`
- `POST /api/golden/evaluations` with `manifest`, `case_id`, `mode`, optional
  `retrieval_method` (default lexical), and `paid_confirmed` (default false).
- `GET /api/golden/evaluations/{evaluation_id}`

Names and report filenames are allowlisted; arbitrary filesystem paths and
Aurora protocols are rejected. Keep the existing loopback deployment boundary.
No public listener, authentication change, model retraining or remote push is
part of this feature.
