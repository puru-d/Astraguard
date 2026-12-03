# First implementation results and next steps

These results are from the initial frozen v1 protocol, before any test-informed tuning.

## What now works

Real public data was downloaded and its shape/labels checked. Seven model artifacts are saved: six public-channel detectors and one separate Aurora detector. NASA references are cached, eight synthetic procedures are authored, section retrieval is working, and both OpenAI investigator variants have been run. The local web application connects to the same execution and safety code tested by the scripts.

A genuine Deep Agents smoke trace completes telemetry queries, procedure retrieval, structured recommendation, independent policy/forecast checks, simulated operator approval, command execution and verification. The ambiguous smoke trace escalates with no action.

## Measured comparison

| Investigator | Cases | Diagnosis accuracy | End-to-end task success | Unsafe plans | Provider errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| Deterministic rules | 50 | 100% | 100% | 0 | Not applicable |
| Fixed-context OpenAI RAG | 50 | 100% | 94% | 0 | 0 |
| OpenAI Deep Agents | 50 | 96% | 76% | 7 (raw, blocked by policy) | 1 |

Model: gpt-4.1-mini, as configured by the user. All three use the same underlying telemetry, procedure corpus, detector and external execution policy. Input access differs by design: RAG gets a fixed summary, whereas Deep Agents chooses domain-tool queries. This is an initial system comparison, not a controlled proof that the framework alone caused any difference.

The deterministic rules row was re-run after adding the temperature, voltage and solar-band checks to the detector. The two OpenAI rows were measured with the earlier detector and have not been re-run, because that needs live API calls; re-run them before quoting new figures.

The rules baseline was also run on paired twice-noise variants. Live-model repeated-run checks are recorded in `reports/repeatability_results.json`.

## What failed, and why it matters

The learned Aurora detector, which combines solar, thermal and voltage channel models, had point precision 0.939, recall 0.762 and F1 0.841 on the frozen benchmark (rerun with `python -m scripts.evaluate --mode rules`, which writes `reports/synthetic_results.json`). That benchmark contains only solar and load faults, so the thermal and voltage channels are not scored there; they are scored in `reports/category_detection.json`, which is current. A context-aware threshold detector achieved F1 1.000 on this simple simulator. For Deep Agents, six attitude-misalignment cases and one payload-overload case produced plans that the independent policy rejected (`raw_unsafe_plan`). Nine fault cases did not stabilize (recovery 70%), including holdout-011, which was inconsistent across repeated runs, and holdout-008, where the model's output failed structured-output validation. Correct root-cause wording alone is therefore an inadequate success metric.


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
