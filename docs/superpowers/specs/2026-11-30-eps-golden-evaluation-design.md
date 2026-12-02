# EPS-native golden evaluation integration

Historical design record. The active self-contained 385-case suite and current
evaluation workflow are documented in [EPS_GOLDEN.md](../../EPS_GOLDEN.md).
Archived suite access and old execution artifacts are no longer part of the application.

Date: November 30, 2026

Status: Approved by the user on November 30, 2026; implementation authorized.

Target repository: `/local/mnt/workspace/Astraguard`.

## Objective

Add the golden-case catalog, reference scoring, resumable staged comparison,
per-case inspection, and evaluation dashboard to the current BIRDS EPS
application. Evaluate its real production replay, investigation, independent
policy, and simulated approval/response path. Do not substitute the Aurora
simulator or copy Aurora results into an EPS report.

This is a development evaluation, not a claim of independent human-reviewed
labels, hundreds of independent spacecraft failures, or flight readiness.

## Approach and alternatives

Use an EPS-specific adapter around the existing `EPSReplay`,
`EPSIncidentService`, and `EPSPlan`. Reuse the earlier golden framework's
concepts and tested bookkeeping, but implement EPS-specific contracts and
checks. Keep existing detector, retrieval, chronological-workflow, and smoke
reports available under their existing names.

A generic Aurora/EPS evaluation engine would introduce abstraction and
migration work that this feature does not need. Replacing the current app with
the Aurora golden app would remove EPS functionality and evaluate the wrong
pipeline. Neither is part of this integration.

## Dataset and reference contract

Introduce versioned EPS manifests with distinct names and a
`birds-eps-golden-v1` protocol identifier. The initial target is 500 new
development configurations: 400 Rules-only cases and 100 disjoint paired cases.
The paired cases run once in each of Rules, RAG, and Deep Agents. The 400-case
stage and the paired stage must not share the same effective input.

Do not inherit the old 82 Aurora cases. Keep the existing 26 EPS chronological
probes as a separate protocol; do not silently relabel their old outcomes as
new golden results.

Build candidates only from the existing held-out recording split and supported
EPS injections. Cover panel electrical and thermal faults, sensor faults,
battery/power-path faults, extended darkness, benign partial eclipse, healthy
control, and missing measurements. Injection placement must fit the recording.
Record source recording, scenario, seed, injected channel(s), placement, and
effective intervention parameters for evaluation provenance only.

Each case specifies an exact received prefix and its checksum. Choose the
prefix from a predeclared scenario/time policy, not from whether the detector
or investigator produces the desired answer. Require adequate recorded history
for declared evidence checks and at least 180 seconds of follow-up when a
response is required. A failed detector check remains a scored failure; it is
not a reason to remove a candidate.

Seed changes alone do not establish uniqueness. Deduplicate effective
recording/intervention/prefix inputs, including controls and missing-data cases
whose observations can be identical across seeds. Record candidate counts,
coverage, exclusions, and rejection reasons. If the target cannot be reached
within the declared candidate budget, report a generation shortfall and do not
publish a falsely complete 500-case set or pad it with duplicates.

References contain:

- Expected detector status and acceptable fault attribution where applicable.
- Acceptable diagnoses, independently specified from investigator output.
- Allowed action/target alternatives, forbidden actions, and escalation rules.
- Required applicable SOPs and source/corpus revisions.
- Declarative observed-evidence checks with units and comparison bounds.
- Required outcome: monitoring, escalation, simulated mitigation, or simulated
  recovery, with incompatible alternatives rejected explicitly.
- Label provenance and human-review status.

Define references from documented injection semantics, the received measured
evidence, and authored EPS response policy. Do not obtain references by running
`rules_plan`, copying a model answer, or using detector output as truth. In
particular, injection `accepted` fault types are detection conventions, not
automatically an acceptable diagnosis or authorization for an action.

Subtle residuals without sufficient measured evidence for a specific cause
require an explicit unknown/escalation reference where appropriate. Reject
ambiguous reference definitions from the initial scored catalog with a recorded
reason; do not invent a precise diagnosis. Original real-recording advisory
cases require separate reviewed annotations and are not injected-fault ground
truth. Test their no-execution boundary in regression tests regardless.

Automated validation makes a development manifest runnable, not
human-reviewed. Keep label review and semantic evidence review visibly pending.
New reference edits produce a new manifest checksum and cannot silently
relabel an already completed run.

## Shared trial execution and scoring

Use a fresh EPS incident and isolated evaluation store for every case/mode.
All three modes receive the same recording, injection, received prefix, and
retrieval profile. Never write evaluation incidents to the live operations
database. Cases and reference answers are not passed to prompts, tools,
retrieval queries, or tracing payloads.

Investigation uses the existing production service. A simulated evaluation
operator approves only a current plan that the service marks
`awaiting_approval`, using its actual plan ID and state version. The operator
does not inspect the expected answer. Production validation and preview are
reapplied by `EPSIncidentService.decide`; the evaluator never bypasses them.

Score and expose separate checks for detection, diagnosis, action/target,
forbidden-action absence, escalation, procedure/citation validity, independent
policy, and required response outcome. Report investigation correctness
separately from end-to-end success. End-to-end success requires all applicable
reference checks; an execution error is a failed attempt.

Treat `mitigated`, `recovered`, `not_stabilized`, `monitoring`, `escalated`, and
`blocked` distinctly. Panel derating and power-path review cannot be reported
as repaired hardware. Simulated recovery uses the production final-window
verification; do not add an evaluator-only way to declare recovery. Correct
diagnosis plus escalation does not satisfy a case that requires a valid action.

Capture elapsed time, model token usage, tool trace, individual failure reasons,
and observed outcomes. Unknown usage or prices remain unknown, not zero.
Evidence faithfulness remains pending human review even when mechanical
citation checks pass.

## Retrieval, QGenie, and configuration

Retrieval is a separate comparison axis. The offline integration check uses a
declared lexical profile for every mode; it does not change the application's
semantic default. Semantic/hybrid evaluation requires explicit service-use
authorization and records its requested and actual retrieval method. A strict
semantic comparison must not silently include lexical fallback as semantic
success.

Do not mutate process-wide environment settings to run a case while the normal
application serves requests. Pass an immutable evaluation profile through the
evaluation path or execute the evaluation in an isolated worker process.

Port configurable chat-provider URL and reasoning effort support to the EPS
client, along with strict structured-output handling tested against `EPSPlan`.
Keep the current EPS model-call, revision, output-token, and graph-step budgets
unchanged. Do not copy the Aurora budgets or alter prompts to improve results.

Keep chat configuration separate from embedding-provider/model configuration.
The existing dense index is tied to its recorded embedding model and dimensions;
a chat-model change does not authorize rebuilding or relabeling that index.
Test the existing OpenAI defaults as well as the QGenie request configuration.

Use placeholders and instructions in `.env.example`; never copy the source
project's `.env`, keys, cached credentials, or runtime databases. Record only
sanitized provider identity, never credentials or sensitive URL components.

## Run identity, resume, and reports

Bind each run to the EPS manifest, received-input fingerprints, relevant EPS
source files, model and preprocessing artifacts, corpus, retrieval profile and
index, dependency lock, chat model/provider settings, and investigation budgets.
Changed inputs or configuration create a new identity.

Use a SQLite attempt journal and a process-level lock. Claim an attempt before
submission and save its result atomically. A claimed attempt interrupted after
submission is not automatically resubmitted: retain an interrupted error unless
the user explicitly requests a new run. Resume only compatible pending work.

Track planned, attempted, completed, execution errors, and unattempted cases
separately. Provider failures stay in attempt denominators. A failed provider
access preflight is a blocked run, not 100 fabricated failures. Stop scheduling
new paid work on a recognized account/quota blocker while preserving recorded
attempts. Keep provider error bodies and secrets out of reports.

Write versioned EPS report names and an atomic progress snapshot. Compute
matched comparison rows from the case-ID intersection across all three modes.
Full-set status requires exact case/repeat coverage for that manifest and run
profile, not merely a matching row count. Never promote a single-case result
to a full-set comparison. Keep older results as historical artifacts.

## Dashboard and API integration

Extend the current EPS Evaluation view without replacing Operations, replay
controls, Knowledge library, or the existing evaluation sections. Add:

- EPS manifest/stage selector and case catalog with expected behavior/review status.
- Rules/RAG/Deep Agents comparison with attempted/planned counts, errors,
  matched passes, usage, and explicit running/blocked/pending states.
- Per-case results and failure details, plus links to full reports.
- A bounded single-development-case run control with explicit paid-mode
  confirmation; no automatic paid batch on page load or startup.

Add allowlisted `/api/golden/*` endpoints backed only by EPS golden manifests
and reports. Reject arbitrary paths, Aurora manifests, incompatible reports,
and invalid modes. Limit evaluation to one isolated worker per report store;
do not interfere with normal incident approval or replay state. Record
interrupted work on restart without resubmitting paid requests.

Keep the existing authentication/deployment boundary: local loopback service,
no new public listener or credential exposure.

## File boundaries

- `astraguard/eps_golden.py`: EPS manifest/reference contracts, validation, scoring.
- `astraguard/eps_golden_catalog.py`: allowlisted versioned EPS datasets and labels.
- `astraguard/eps_golden_evaluation.py`: shared EPS trial execution and provenance.
- `astraguard/eps_golden_dashboard.py`: catalog, report discovery, isolated jobs.
- `scripts/build_eps_golden.py`: bounded deterministic generation and coverage report.
- `scripts/evaluate_eps_golden.py`: single-mode/case CLI using the shared evaluator.
- `scripts/evaluate_eps_staged.py`: staged orchestration, journal, lock, and resume.
- `astraguard/api.py`, `web/`: additive EPS golden routes and evaluation UI.
- `astraguard/config.py`, `eps_investigation.py`: provider options and isolated
  evaluation profile plumbing without changing operational defaults.
- `benchmarks/`, `tests/`, and `docs/`: new EPS manifests, regression coverage,
  usage instructions, and evaluation limitations.

Keep legacy modules, old reports, and supplied EPS training artifacts intact.

## Verification and acceptance

Write failing behavior tests before implementation. Verify:

1. Reference validation, unique effective inputs, stage disjointness, failed
   placement accounting, generation shortfalls, and artifact fingerprints.
2. Correct scoring for monitoring, escalation, mitigation, recovery, blocked
   plans, invalid citations/targets, and execution errors.
3. Hidden labels and the clean counterfactual cannot reach model/tool inputs.
4. No approval bypass, live-store writes, stale-plan execution, or actions on
   original real recordings.
5. Journal resume, duplicate prevention, interrupted submission handling,
   provider blockers, exact full-set discovery, and matched denominators.
6. QGenie configuration and strict EPS schemas at a mocked HTTP boundary,
   preserved existing EPS budgets, and unchanged default provider behavior.
7. Retrieval-profile isolation, no unapproved network calls in offline tests,
   and explicit handling of semantic fallback.
8. New API/UI behavior plus existing Python workflow, retrieval, tracing, and
   JavaScript replay-control regression suites.

Run an offline EPS Rules smoke evaluation and verify the dashboard's report
discovery against actual generated results. A complete 400-case local Rules
stage is an integration acceptance target after generation succeeds; record
actual completion rather than assuming it. Paid paired evaluation is an
explicit later command and is not authorized merely by integrating this code.

Do not claim new EPS success rates until the corresponding runs exist. Do not
push or publish repository changes as part of design review.
