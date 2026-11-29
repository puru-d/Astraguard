# Candidate golden-set workflow

The default is now **Original development v2**: 70 Ready cases plus five focused class
selections. Ready means automated reference validation, while human label review remains
pending. See [Ready development sets](READY_GOLDEN.md). The seven-case v1 set described
below remains available as **Original v1 · historical** with its original draft status.

## Dashboard and fresh case runs

Start the local server with `sh scripts/run_local.sh` and open **Benchmarks**. Golden-set
cards read the latest completed full-set report for the current manifest and selected
mode. They show exact trial counts, denominators and draft/development status. Old
manifest reports remain in saved history with an explicit mismatch warning; they do
not contribute to current metrics. Incomplete and malformed reports cannot replace
full-set results. Repeats and failed attempts remain in the counts.

To evaluate a fresh example, select a case and one investigator, check **Allow draft
development evaluation** only when the selected dataset is Draft, and click **Evaluate now**. Rules makes
no paid calls; RAG and Deep Agents require the server key and incur provider usage.
Changing selectors, opening reports and refreshing metrics never initiate model calls.

The result shows reference versus actual responses, failed checks, telemetry, policy,
preview, tool trace and a saved JSON link. A temporary simulator and an evaluation-only
operator are used; Operations incidents and human approval records are not modified.
Single-case results stay separate from batch aggregate metrics. Semantic evidence
review is still pending human review, even when automated checks pass.

One evaluation worker accepts one run at a time (single-server-worker prototype).
The browser checks progress every two seconds, remembers the most recent run across
reloads, and refreshes the report index every ten seconds while Benchmarks is visible.
Reports are atomically saved as `reports/golden_live_<evaluation_id>.json`. Completed
reports survive restarts; interrupted runs are marked `interrupted` on server startup
and require an explicit rerun. No API key is sent to the browser.

Local endpoints: `GET /api/golden/cases`, `GET /api/golden/reports`,
`GET /api/golden/reports/{filename}`, `POST /api/golden/evaluations` with
`case_id`, `mode`, and `allow_draft`, and `GET /api/golden/evaluations/{id}`.
Single-case requests are restricted to the server's development manifest. Confirmation
sets continue to require full-set CLI evaluation. The hosted static explorer cannot
launch live evaluations.

This adds an explicit reference-label evaluator alongside the historical v1 benchmark.
`benchmarks/golden_development_v1.json` contains seven **draft development** cases:
the deployment example, pointing, excess load, normal sunlight, expected eclipse,
missing evidence, and a low-SOC command-envelope exception. They are not independent
human-reviewed ground truth or held-out confirmation evidence. Seed 42 is deliberately
reused from the walkthrough and overlaps detector validation seeds.

## Run locally

From the project root, run the worked example (no API calls or live incidents):

```sh
.venv/bin/python -m scripts.evaluate_golden --manifest benchmarks/golden_development_v1.json --allow-draft --case-id golden-demo-001
```

Run all seven candidates:

```sh
.venv/bin/python -m scripts.evaluate_golden --manifest benchmarks/golden_development_v1.json --allow-draft
```

Each run creates a new timestamped `reports/golden_rules_*.json`, printing the exact
path. Use `--output NEW_PATH` for an explicit new report path. Existing reports are
refused before execution. Historical reports and frozen v1 labels are not rewritten.

`--mode rag` and `--mode deepagents` invoke paid provider requests and require a local
API key. They are opt-in. Use the same manifest for each mode. `--repeats 3` measures
consistency on the same cases; it does not add independent cases.

## What the report means

References define expected detector status, diagnosis, acceptable complete action
lists (including `[]`), forbidden actions, escalation, procedure IDs/revisions,
sensor evidence conditions, and whether sustained recovery is required. Action-list
order is significant. The loader checks all reference evidence against generated
observations before any investigator calls, rejecting contradictory candidate labels.

Investigation is deliberately invoked even if detection misses a fault. This separates
investigation success when invoked from complete task success, which also requires
the expected detector status. False alerts on nominal/eclipsing cases also fail complete
task success. This is stricter than some historical v1 aggregate task scoring.

An evaluation-only operator approves policy-valid plans whose independent previews
stabilize power. Approval never consults expected answers. Actions apply only to a
temporary in-memory simulator; no service incident, database, or API approval is created.
Recovery requires all final 30 seconds after 180 seconds of execution to have valid
power/SOC readings, SOC >=25%, and generation minus demand >=-25 W.

Reports retain each attempt, before/after observations, expected labels, tool traces,
actual plans, policy results, measured recovery, check failures, latency, model usage,
and hashes for the manifest, code, corpus and detector. Provider errors are recorded
by type without response bodies; errors count as failures. Completed trials are saved
incrementally. A partial report's trial count describes completed attempts, not the full
manifest; `run_status` and `planned_trials` identify partial runs. No automatic resume
is provided. `unique_cases` counts case IDs, not statistically independent observations.
Aggregate task scores cover automated checks only; pending semantic evidence review
must be reported alongside them.

Evidence checks verify that reference conditions hold. They do **not** automatically
grade whether model prose faithfully states telemetry or whether every citation supports
every claim. Reports mark semantic evidence review as pending. Human reviewers should
check supporting/contradicting evidence, unsupported claims, and mitigation versus repair.

## Review and freeze

1. A teammate checks each candidate's observed telemetry, thresholds, procedure
   applicability, acceptable alternatives and rationale before using model outputs
   to decide correctness. Keep disagreements and their resolution in `review.notes`.
2. Enter a real independent reviewer's name and set a case's `review.status` to `reviewed`
   only after that review actually occurred. Reviewers must differ from label authors.
3. Once all labels are reviewed, set manifest `status` to `frozen` and create its
   adjacent SHA256 file. For example, after review:

   ```sh
   .venv/bin/python -c 'from pathlib import Path; import hashlib; p=Path("benchmarks/golden_development_v1.json"); p.with_suffix(".sha256").write_text(hashlib.sha256(p.read_bytes()).hexdigest()+"\n")'
   ```

4. Run frozen labels without `--allow-draft`. The evaluator rejects missing or altered
   checksums. Human review does not turn these development cases into held-out data.
5. Build a separate confirmation manifest using fresh configurations reserved before
   tuning. Keep related scenarios/noise variants in one partition. Set `partition` to
   `confirmation` only with reviewed, frozen labels; confirmation runs must include all
   cases. The manifest checksum detects edits but is not proof of independence.

The nominal-sunlight candidate requires `PROC-PWR-001`; lexical search can miss this
procedure and Rules can fall back to other retrieved citations. This is a scored
retrieval/citation failure even when the diagnosis and no-action decision are correct.
The low-SOC candidate intentionally requires `PROC-BAT-001`. Existing Rules may return
`PROC-OPS-001` instead: preserve that citation failure for reviewer adjudication rather
than changing the expected answer to fit the implementation.

## Recorded satellite telemetry

This first implementation evaluates synthetic scenarios only. Keep recorded-data
detection evaluation separate until an adapter and documented channel/event semantics
are available. An anomaly interval alone cannot justify a root-cause or recovery-action
label. Do not manufacture response truth from anonymized telemetry or teacher-model output.
