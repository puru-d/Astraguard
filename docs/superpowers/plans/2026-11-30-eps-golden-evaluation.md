# EPS Golden Evaluation Implementation Plan

Historical implementation record, not current execution instructions. The active
v2 suite, checkout workflow and commands are documented in [EPS_GOLDEN.md](../../EPS_GOLDEN.md).
The original case-count targets and archived execution artifacts below are superseded.

> **For agentic workers:** Use superpowers:executing-plans for the tightly coupled evaluator tasks and superpowers:subagent-driven-development for bounded provider/UI tasks. Follow test-driven development and review each delivered diff.

**Goal:** Integrate EPS-native golden evaluation without replacing the BIRDS application.

**Architecture:** Typed EPS references feed an isolated production-service evaluator. A deterministic builder publishes disjoint development stages, a locked journal drives resume, and the current website consumes allowlisted EPS reports.

**Tech Stack:** Existing Python/Pydantic/FastAPI, SQLite, NumPy/pandas, and vanilla JavaScript/Node tests. Keep the existing dependency lock.

**Spec:** `docs/superpowers/specs/2026-11-30-eps-golden-evaluation-design.md`

## Global Constraints

- Work in the user-requested `/local/mnt/workspace/Astraguard` checkout on `vineetj`; preserve existing EPS and legacy behavior.
- Protocol is `birds-eps-golden-v1`; target 400 Rules-only plus 100 disjoint paired cases, with no inherited Aurora labels/results.
- Preserve EPS budgets: 3,000 output tokens, 60-second requests, one retry, eight agent model calls, 24 graph steps, and at most one policy-feedback revision.
- No paid requests, embedding requests, tracing export, credential copying, model retraining, publishing, or pushing during integration verification.
- References never come from detector or investigator answers. Generation shortfalls and unplaceable injections are explicit.
- Evaluation uses a private store and production approval/preview checks. Mitigation is not recovery.
- Use `apply_patch` for edits; generated manifests and reports come from their tested generators/runners.

## Task 1: Provider configuration and retrieval isolation

**Files:** Modify `astraguard/config.py`, `astraguard/eps_investigation.py`, `astraguard/eps_service.py`, `.env.example`; create `tests/test_eps_provider_configuration.py`.

**Interfaces:** Produce `chat_options()`, `chat_model()`, `chat_configured()`, `chat_metadata()` in config. Add optional keyword-only `retrieval_method=None, allow_retrieval_fallback=True` to `EPSIncidentService` and `eps_investigation.investigate`; pass them to Tools and `search(..., method=..., allow_fallback=...)` without changing environment variables.

- [x] Write request-boundary tests for separate `EPS_CHAT_BASE_URL`, `EPS_CHAT_API_KEY`, `EPS_CHAT_MODEL`, and `EPS_CHAT_REASONING_EFFORT`, falling back to existing OpenAI settings only for chat.

```python
def test_explicit_chat_gateway_does_not_change_embedding_environment(monkeypatch):
    monkeypatch.setenv('EPS_CHAT_BASE_URL', 'https://gateway.invalid/v1')
    monkeypatch.setenv('OPENAI_BASE_URL', 'https://embedding.invalid/v1')
    from astraguard.config import chat_options
    assert chat_options()['base_url'] == 'https://gateway.invalid/v1'
    assert os.environ['OPENAI_BASE_URL'] == 'https://embedding.invalid/v1'
```

- [x] Run focused tests, observe missing behavior, implement helpers and strict EPSPlan output for RAG, agent, and policy revision. Preserve all budgets and prompts.
- [x] Test the real client at a mocked HTTP boundary plus production retrieval profile propagation, and default behavior when no override is supplied.
- [x] Review only this task's diff and record tests. Do not change the main API or web files in this task.

## Task 2: Contracts, scoring, and deterministic generation

**Files:** Create `astraguard/eps_golden.py`, `astraguard/eps_golden_catalog.py`, `scripts/build_eps_golden.py`, `tests/test_eps_golden.py`.

**Interfaces:** `GoldenManifest`, `GoldenCase`, `ExpectedResponse`, `EvidenceCheck`; `load_manifest(path)`, `prefix_digest(replay)`, `validate_case(case, replay)`, `score_response(expected, event, investigation, outcome)`, `summarize(rows)`. Catalog constants `ALL_STAGE`, `RULES_STAGE`, `COMPARISON_STAGE`, `STATUS_FILE`, `NAMES`.

- [x] Write independent literal scoring tests for monitoring, escalation, mitigation, recovered/not-stabilized, wrong target/SOP, error denominators, and duplicate fingerprints.

```python
def test_escalation_does_not_satisfy_required_mitigation(panel_reference, panel_result):
    panel_result['plan'].update(actions=[], escalation_required=True)
    scored = score_response(panel_reference, {'status': 'anomaly', 'events': []},
                            panel_result, 'escalated')
    assert scored['task_success'] is False
    assert 'outcome_correct' in scored['failure_reasons']
```

- [x] Observe RED, then implement strict contracts, evidence predicates, and EPS-specific scoring. Define all list alternatives explicitly; no wildcard action acceptance.
- [x] Implement bounded candidate generation, round-robin over supported scenarios and held-out recordings. Select deterministic prefix times from intervention placement and predeclared benign prefix times, never from detection success.
- [x] Deduplicate both effective intervention families and observed prefixes; distribute scenario quotas across the two disjoint stages. Maximum 10,000 candidate constructions. Publish coverage on shortfall but no misleading full dataset.
- [x] Validate measured evidence, source split, exact prefix length/time, and post-action availability without calling the detector or investigator. Write manifests and checksums atomically only after validation.
- [x] Run focused tests and a small real-data generation probe; freeze generation rules before full generation.

## Task 3: Shared evaluator, journal, and CLI

**Files:** Create `astraguard/eps_golden_evaluation.py`, `scripts/evaluate_eps_golden.py`, `scripts/evaluate_eps_staged.py`, `tests/test_eps_golden_evaluation.py`.

**Interfaces:** `EvaluationProfile(retrieval_method='lexical')`; `run_case(case, mode, profile) -> dict`; `provenance(profile, mode) -> dict`; atomic JSON export; `Journal.trial(run_id, case, mode, runner)`; `mode_status(rows, planned)` and `save_progress(...)`. Reuse production service with Task 1 keyword arguments.

- [x] Write RED tests for private-store execution, oracle-blind approval, exact response state scoring, source/config identity changes, journal resume and interrupted claim retention.

```python
def test_claimed_request_is_not_submitted_again(journal, case):
    journal.claim('run', 'rag', case.case_id)
    row = journal.trial('run', case, 'rag',
                        lambda: pytest.fail('request was submitted twice'))
    assert row['error_type'] == 'InterruptedAttempt'
    assert row['task_success'] is False
```

- [x] Implement one-worker process locking, atomic snapshots, sanitized errors, provider preflight for explicitly enabled paid modes, and exact matched case intersections.
- [x] Default CLI is offline lexical Rules. Require `--paid` for chat or nonlexical retrieval. Keep completed/single-case reports distinct and immutable by run identity.
- [x] Validate manifests and dependencies before any provider call; keep quota-preflight failures out of trial denominators and mid-run errors in them.
- [x] Test focused journal/export behaviors and run a real Rules smoke through `EPSIncidentService`.

## Task 4: Dashboard integration

**Files:** Create `astraguard/eps_golden_dashboard.py`, `web/golden.js`, `tests/test_eps_golden_dashboard.py`, `tests/golden_controls.test.cjs`; modify `astraguard/api.py`, `web/index.html`, `web/style.css`.

**Interfaces:** `/api/golden/cases?manifest=...`, `/api/golden/reports?manifest=...`, `/api/golden/reports/{filename}`, POST `/api/golden/evaluations`, GET `/api/golden/evaluations/{evaluation_id}`. Request fields: `manifest`, `case_id`, `mode`, `paid_confirmed` (default false), `retrieval_method` (default lexical).

- [x] Test path allowlists, EPS protocol rejection, malformed/stale report handling, exact full-set coverage, explicit paid confirmation, and one-worker conflicts before adding routes.
- [x] Implement catalog/report discovery with lazy loads, preserving old EPS routes and startup behavior when no golden manifests exist.
- [x] Launch single-case jobs in isolated child processes using the same CLI and private environment/store. Reconcile interrupted jobs without rerunning them. No paid job on page load/startup.
- [x] Add a separate golden section in the existing Evaluation view. Render pending/blocked/running/complete status, scenario catalog, expected response, review status, matched denominators, and raw report links with escaped content.
- [x] Test shipped JavaScript with mocked HTTP/DOM boundaries, run existing replay controls, and verify existing EPS API still responds.

## Task 5: Generation, end-to-end verification, and handoff

**Files:** New EPS manifests/reports under `benchmarks/` and `reports/`; `docs/EPS_GOLDEN.md`; additive README/EVALUATION documentation.

- [x] Generate the full 500-case target with coverage/rejection accounting; verify 400/100 disjointness and no duplicate effective inputs.
- [x] Run the complete local Rules evaluation for both stages (500 total) through the resume journal. Keep paid rows pending.
- [x] Verify report discovery, exact case coverage, unchanged source fingerprints, explicit label-review status, and no results copied from Aurora.
- [x] Run `.venv/bin/python -B -m pytest tests -q` and `node --test tests/*.test.cjs`; use targeted reruns only when failures identify a change.
- [x] Review the final diff for unintended existing workflow changes and secrets; document actual tests and measured results, not predictions.
- [x] Leave integration in the requested checkout with no remote push or paid evaluation.

## Execution record

- Design approved; baseline environment setup in progress.
- Working in place is intentional: the user explicitly requested integration in this checkout; no worktree relocation or branch switch.
- Tight evaluator dependencies are implemented locally. Bounded provider/UI work may use skill-directed subagents with disjoint write sets.
- Complete November 30, 2026: 193 Python and 19 JavaScript tests pass; final offline Rules reports record 299/400 and 75/100 passes with zero execution errors. Exact 500-case coverage, journal completion and current fingerprints verified against the running local app.
- Paid modes and human label/evidence review remain pending. Work stays uncommitted on `vineetj`; no remote push, model retraining, credential copying or paid calls. Detailed review decisions and the bounded residual timestamp correction are recorded in the retained local task ledger.
