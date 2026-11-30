> Archived Aurora v1 experiment documentation. The primary application is now BIRDS EPS v2; see [EPS_MIGRATION.md](EPS_MIGRATION.md) and [EPS_RAG.md](EPS_RAG.md). These earlier results remain preserved.

# Explaining AstraGuard to faculty

## A 60-second introduction

We built a simulated spacecraft anomaly-response application. Three different causes can produce a power shortfall: reduced array deployment, poor sun pointing, and excess payload demand. A saved detector raises an incident. The investigator can inspect sensor readings and trends, retrieve versioned procedures, and preview a response. The operator reviews a policy-checked plan before any simulator action executes. Recovery is checked against resulting telemetry rather than declared by the language model.

We keep two experiments separate. Real SMAP/MSL telemetry evaluates detection. Our simulator supplies controlled diagnosis and recovery cases with hidden ground truth. We compare deterministic rules, fixed-context retrieval and a tool-using OpenAI investigator, and report where simpler methods do better.

Update the comparison sentence to distinguish completed experiments from planned ones. A successful live smoke test proves wiring, not statistical model superiority.

## Show this demo

1. Open the local website; state that this is a simulator and identify the chosen investigator mode.
2. Choose solar-array deployment, seed 42, severity 0.70. Run the scenario.
3. Point out generation versus demand and the battery trend. Explain that a low-power alert alone does not prove a root cause.
4. Investigate. Expand a procedure passage and actual tool trace. Explain the distinction between synthetic operating instructions and NASA background references.
5. Review the plan and preview. For deployment, reducing demand mitigates the deficit; it does not repair the mechanism.
6. Enter the simulated operator's name and approve. Show the execution marker, actual post-action generation/demand and sustained outcome.
7. Create an ambiguous case. Explain missing sensors, withheld diagnosis and escalation.
8. Open Benchmarks. Show real-data weaknesses and the strong rules baseline. Explain why the final agent comparison is necessary.

Prepare a short backup recording only after confirming the browser flow and audio. The old midterm recordings are not working-application demos.

## Code walkthrough

| Faculty question | Where to look | Explanation |
| --- | --- | --- |
| Where is the ML? | `scripts/train_models.py`, `models/` | Isolation Forest fitted on nominal data; separately calibrated thresholds; inference uses saved artifacts. |
| What are the inputs and output? | `astraguard/detection.py` | Named observed features produce an anomaly score and incident status; not a diagnosed cause or calibrated probability. |
| What is agentic? | `astraguard/investigation.py` | In Deep Agents mode the model chooses evidence/retrieval/preview calls. The rules mode does not impersonate an LLM. |
| How does retrieval work? | `astraguard/knowledge.py` | TF-IDF retrieves procedure sections, returning real IDs, revisions, passages and provenance. |
| Are the procedures real NASA commands? | `knowledge/procedures/` | No. They are declared Aurora simulator procedures, informed by general NASA references. |
| What prevents unsafe actions? | `astraguard/safety.py`, `service.py` | Independent schema, applicability and sensor checks; valid preview; explicit operator decision bound to the plan/state. |
| Could the agent execute anyway? | Domain-tool definitions | No live execution or approval tool is exposed to the model. |
| How is recovery measured? | `simulator.py`, `service.py` | The action changes dynamics; sustained observed power/SOC checks determine outcome. Approval does not reset faults. |
| Is the test data leaked? | `benchmarks/`, `scripts/evaluate.py` | Frozen labels and seed/config stay in scoring; only observations enter tools. Train/validation/test seed ranges differ. |
| Why are the real scores low? | `reports/real_telemetry_results.json` | A simple novelty baseline and fixed train-only calibration struggle on these signals. We report this rather than tune on test labels. |
| Why use an agent if rules work? | Baseline comparison | It remains an empirical question. Current simulator cases are easy for rules; agent value must be demonstrated on additional justified evidence/retrieval challenges. |

## Questions to practise

- Why doesn't eclipse automatically mean a fault?
- Why does solar-array position make some diagnoses easy?
- How can the model distinguish missing telemetry from normal measurements?
- What does the anomaly score mean, and why isn't it a probability?
- What constitutes an unsupported recommendation or failed recovery?
- Which details are physically motivated and which are arbitrary simulator assumptions?
- What changes if the procedure corpus contains a distractor or outdated revision?
- Are latency, recovery success and cost denominators clearly defined?
- Can someone reproduce the run from a clean environment?
- What did each team member actually implement or evaluate?

Keep an honest contribution log as team members begin work. Speaker assignments in the old script are not evidence of technical contributions.
