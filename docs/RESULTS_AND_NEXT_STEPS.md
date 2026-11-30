> Archived Aurora v1 experiment documentation. The primary application is now BIRDS EPS v2; see [EPS_MIGRATION.md](EPS_MIGRATION.md) and [EPS_RAG.md](EPS_RAG.md). These earlier results remain preserved.

# First implementation results and next steps

These results are from the initial frozen v1 protocol, before any test-informed tuning.

## What now works

Real public data was downloaded and its shape/labels checked. Seven model artifacts are saved: six public-channel detectors and one separate Aurora detector. NASA references are cached, eight synthetic procedures are authored, section retrieval is working, and both OpenAI investigator variants have been run. The local web application connects to the same execution and safety code tested by the scripts.

A genuine Deep Agents smoke trace completes telemetry queries, procedure retrieval, structured recommendation, independent policy/forecast checks, simulated operator approval, command execution and verification. The ambiguous smoke trace escalates with no action.

## Measured comparison

| Investigator | Cases | Diagnosis accuracy | End-to-end task success | Policy-blocked plans | Provider errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| Deterministic rules | 50 | 100% | 90% | 0 | Not applicable |
| Fixed-context OpenAI RAG | 50 | 100% | 90% | 0 | 0 |
| OpenAI Deep Agents | 50 | 100% | 76% | 6 | 0 |

Model: gpt-4.1-mini, as configured by the user. All three use the same underlying telemetry, procedure corpus, detector and external execution policy. Input access differs by design: RAG gets a fixed summary, whereas Deep Agents chooses domain-tool queries. This is an initial system comparison, not a controlled proof that the framework alone caused any difference.

The rules baseline was also run on paired twice-noise variants. Live-model repeated-run checks are recorded separately; see `reports/repeatability_results.json` when completed.

## What failed, and why it matters

The learned Aurora detector had point precision 0.972, recall 0.683 and F1 0.802. A context-aware threshold detector achieved F1 1.000 on this simple simulator. Five rules/RAG end-to-end failures reflect missed detector alerts despite correct downstream diagnosis and recovery if investigated.

One Deep Agents plan combined load shedding with a pointing action even though pointing prerequisites were not satisfied. Five attitude cases proposed load shedding without an applicable cited load-shedding procedure. The independent policy blocked these proposals. Another attitude case produced no successful recovery. Correct root-cause wording alone is therefore an inadequate success metric.

The real six-channel pilot also shows a weak initial learned detector: macro point F1 is 0.033 versus 0.058 for a robust value threshold. These numbers must not be compared directly with published Telemanom results, which use different models and scoring.

## What to improve next

1. Use development-only cases to investigate detector saturation, feature coverage and threshold calibration. Consider a causal forecasting-error detector and richer contextual features; preserve these initial baselines. If this held-out set guides redesign, create a fresh confirmation set.
2. Make the investigation task meaningfully difficult with justified contextual ambiguity and procedure distractors, instead of manufacturing rule failures. The current explicit sensors make root-cause diagnosis easy for every method.
3. Add an explicit plan-validation feedback tool so the agent can revise an inapplicable candidate before final submission. Keep enforcement outside the model and measure raw invalid attempts as well as final blocked plans. Version the prompt/tools and evaluate on fresh cases.
4. Score citation support and retrieval recall against a separately authored rubric. An existing procedure ID is necessary, but does not by itself establish that every sentence is supported.
5. Confirm operator workflow motivation against primary sources and, if feasible, obtain external feedback on the simulated interface.
6. Choose a Python-capable host for a remotely accessible live application, add real authentication and database-backed approval concurrency, and rehearse using the deployed environment. The private Sites explorer currently hosts recorded artifacts only.

## What to claim at this stage

A functioning and evaluated initial system, with real model calls, actual tool traces, written constraints and visible limitations. We have not demonstrated that agentic orchestration improves over the simpler baseline, nor validated real-spacecraft diagnosis or recovery.
