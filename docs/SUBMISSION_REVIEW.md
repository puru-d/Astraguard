# Final submission review — 3 December 2026

The working submission is the **BIRDS EPS application**, not the earlier Aurora
prototype. Start at [README.md](../README.md). This review maps the professor's
midterm concerns to implemented evidence and makes remaining gaps explicit.
It is not a prediction of marks or evidence of flight readiness.

## What the project demonstrates

A CubeSat operator receives similar electrical-power symptoms from different
causes. AstraGuard replays measured public telemetry, detects unusual channel
relationships, investigates observed evidence against retrieved guidance, and
requires a named human decision before a simulated response. It also supports
monitoring, escalation and explicit abstention when the evidence is insufficient.
The value demonstrated is an inspectable investigation workflow; operational
time savings and improved real-world mission outcomes have not been measured.

| Midterm concern | Implemented evidence | Limit to explain |
|---|---|---|
| Unclear user and pain point | Operator workflow, [walkthrough](PIPELINE_WALKTHROUGH.md), working replay/investigation UI | No operator user study or measured productivity gain |
| Unnamed model and missing real data | Four public BIRDS workbooks; 20 training and 14 held-out recordings; 18 gradient-boosted virtual sensors and 43 causal features; `models/eps_v2/manifest.json` | Fault injections and recovery responses are controlled assumptions; sheets are not independent spacecraft |
| Weak comparison with thresholds | Rule-only, ML-only and hybrid detector comparisons; `models/eps_v2/comparison.csv`; [evaluation protocols](EVALUATION.md) | Hybrid detection improvement does not establish an agent advantage |
| Unclear retrieval and tools | 2,138 chunks; page/chunk provenance; local cosine index with OpenAI `text-embedding-3-small`; BM25/TF-IDF, semantic and hybrid comparisons; `astraguard/eps_knowledge.py` | Team SOPs authorize only experiment actions; NASA references provide engineering context |
| Agent behavior and hypotheses unspecified | Deterministic, fixed-context OpenAI RAG and bounded Deep Agents variants; typed hypotheses, evidence, contradictions and missing evidence; `astraguard/eps_investigation.py` | An LLM can escalate unnecessarily or make an invalid proposal; independent policy still applies |
| Confusable faults and normal context | Generation, battery/power-path and measurement mechanisms; eclipse/benign cases; ambiguous/missing-evidence cases | Saved large golden suite excludes 115 expected-unknown cases; it is incomplete for abstention evaluation |
| Undefined safety and human role | Source/target checks, read-only preview, plan/version-bound approval, duplicate/stale rejection, report acknowledgement, execution-time revalidation; `astraguard/eps_safety.py`, `eps_service.py` | Human review is a local prototype audit, not authenticated mission command authorization; passage linkage is not expert semantic verification |
| Missing reproducible evaluation | Frozen detector/retrieval inputs, retained chronological workflow failures, saved 385-case golden source/evidence, offline rescoring | Golden labels await human review; Linux reference runner and live investigator are separate configurations |
| Architecture disconnected from UI | Live FastAPI backend, persisted SQLite incidents, actual model/retrieval/tool results, source display, operator decisions and post-response checks | Local deployment verified; Docker image build and current interactive visual review remain unverified |
| Unmeasured latency/cost and robustness | Saved live-call timings, bounded provider/agent calls, noise/quality scenarios, optional LangSmith traces | No complete repeated-trial latency/cost study or comprehensive robustness guarantee |

## Results that can be defended

Keep the experiments separate. Details and denominators are in [EVALUATION.md](EVALUATION.md).

- **Injected batch detection:** hybrid recall 94.0%, event precision 99.7%,
  benign-run alarm rate 2.4%. This is not an end-to-end recovery success rate.
- **Small chronological workflow probe:** 16/19 fault recall and 17/25 first-alert
  diagnosis. Some early/generic alerts and failures remain in the saved evidence.
- **Retrieval wording test:** semantic hit@6 32/35 versus lexical 24/35; only
  2/4 held-out engineering-reference passage questions were hits. Judgments are
  team-authored and incomplete, not an external certified benchmark.
- **Saved golden development suite:** Rules 337/385, RAG 263/385, Deep Agents
  127/385 selected passes. The reference uses lexical retrieval and mixed-model
  error-only retries, not the current live semantic/OpenAI configuration.
  1,155 selected results derive from 1,589 attempts. All labels remain pending
  human review. See [the provenance and limitations](../evaluation/README.md).
- **Live prompt v2.1 smoke:** `reports/human_review_live_smoke_v21.json` contains
  three development checks, including an actionable RAG plan and conservative
  non-action outputs. Three checks do not establish statistical agent quality.

The saved comparison does **not** demonstrate that Deep Agents outperforms
rules. Preserve that result and discuss it as a limitation and research finding.
Do not replace it with newer smoke checks or conceal the differing protocols.

## Verification entry points

Install the full lock and the editable package using the README instructions.
Python 3.13 is verified; the pinned NumPy requires at least Python 3.12.
Direct package constraints match the full lock so an editable installation does
not silently select a different sklearn version for the persisted model.

```bash
# No keys or network needed: model/index integrity, HTTP workflow, approval,
# non-action review, advisory mode, explicit missing-key failure, saved-report tab.
.venv/bin/python -m scripts.check_submission

# Software checks; fixtures force lexical retrieval and disable cloud tracing.
.venv/bin/python -m pytest tests -q
node --test tests/replay_controls.test.cjs tests/saved_evaluation.test.cjs

# Rescore preserved answers and check hashes, without running the benchmark.
.venv/bin/python evaluation/verify_saved.py
```

The current suites contain 70 Python and 18 JavaScript checks. The submission
preflight uses a temporary incident store and ignores `.env` for that process.
It does not train, change saved scores, execute the golden benchmark, validate
live provider quality, or replace interactive browser testing. Its saved output
is [reports/submission_preflight.json](../reports/submission_preflight.json).

This review fixed a missing Docker `COPY evaluation` instruction and an
investigation/rejection race: a late model response must not reopen a completed
rejection. A regression check covers that race. Historical planning text is now
marked as archival to avoid confusing it with the current implemented scope.
The local Docker daemon is unavailable, so the packaging correction is not a
claim that an image has been built or deployed.

## Outstanding submission artifacts

The course requires a final report, slides, demo recording and source; deployment
is optional. The team's [final report](../T05_AstraGuard_Project_Report.pdf),
[presentation](../T05_AstraGuard_Presentation.pptx) and
[demo recording](../T05_AstraGuard_Demo_Recording.mp4) are now included.
The separate Word learning guide remains outside this checkout; the existing
[pipeline walkthrough](PIPELINE_WALKTHROUGH.md) explains the code connections.
**Final content review, team rehearsal and backup playback still need confirmation.**
Removed midterm/planning assets remain in Git history and are not needed to run
the application.

The remaining work should review and rehearse the existing evidence, rather than
add an untested model or broaden the domain:

1. Review the team's final report with the actual contributors and confirm their
   individual speaking roles. Do not infer individual ownership from filenames.
2. Rehearse the slides for ten minutes including the demo, followed by five
   minutes of Q&A. Keep the saved comparison's protocol and limitations visible.
3. Confirm the submitted recording covers replay → investigation → cited plan → human decision →
   simulated mitigation flow, plus an ambiguous/escalation example. Show the
   read-only saved report. Keep a local backup; check that no credentials appear.
4. Rehearse with every teammate. Each person should explain their contribution,
   distinguish real measurements from injected faults, and understand why an
   agent may abstain or perform worse than rules.

Before handing in, update this artifact status to reflect completed deliverables
and identify the exact submitted Git commit. No review can guarantee marks or
predict an unknown evaluator's test inputs.
