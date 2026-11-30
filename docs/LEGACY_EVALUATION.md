> Archived Aurora v1 experiment documentation. The primary application is now BIRDS EPS v2; see [EPS_MIGRATION.md](EPS_MIGRATION.md) and [EPS_RAG.md](EPS_RAG.md). These earlier results remain preserved.

# Evaluation protocol and limits

## Public telemetry detector pilot

Sources: original labels from https://github.com/khundman/telemanom and numeric arrays from https://huggingface.co/datasets/appleparan/telemanom. The original S3 archive returned HTTP 403 during setup. Download URLs, file hashes and shapes are recorded in `data/raw/telemanom/manifest.json`.

The six channels (P-1, P-4, T-1, T-4, M-1, P-10) were selected before fitting. They are a bounded pilot subset, not the whole NASA benchmark. Only the first numeric signal column is used; encoded command columns are excluded. No physical fault interpretation is assigned to anonymized signals.

A separate Isolation Forest is fitted for each channel. Features are current value, differences from one and five samples earlier, and trailing 20-sample mean and standard deviation. These are causal; no future samples enter a feature. The first 70% of official training samples fits RobustScaler and the model. The remaining 30% sets the 99th percentile anomaly-score threshold. The training split is treated as nominal under the benchmark convention, not independently relabelled by this project.

A robust median/MAD value threshold is fitted/calibrated using the same split. Official test labels are used only for scoring. No resampling or time-shuffling occurs. Warm-up samples have shorter trailing windows. Label intervals are inclusive; repeated upstream channel rows are unioned rather than silently discarded.

Report point precision, recall, F1 and average precision, with **no point adjustment**. Event recall counts an annotated interval as detected if any prediction falls within it; delay is the number of samples from onset to first such prediction and is conditional on detection. Event recall must be read alongside point false positives. Sampling delay is reported in samples because no reliable wall-clock interval is assumed.

The initial model has poor real-data recall. Preserve this negative result. Neither this score nor the original Telemanom paper's score can be substituted for the other's protocol.

## Synthetic benchmark

`benchmarks/aurora_holdout_v1.json` freezes 50 test configurations and their truth. SHA256 is verified before scoring. Nominal training seeds 0-39, nominal validation seeds 40-49, and test seeds 10000-10049 are disjoint. Test labels and configurations do not enter investigator tools.

Composition: ten cases each of the three fault families, five normal-sunlight cases, five normal-eclipse cases, ten missing-evidence cases. Severity, onset, SOC and noise vary. The paired robustness condition doubles noise for the same cases; it is not a new independent set.

Metrics:

- **Diagnosis accuracy:** correct primary cause, or normal/unknown as appropriate, over all cases. Also report by truth group.
- **Task success:** correct diagnosis, expected action/no-action choice, valid procedure/policy, correct escalation behaviour, and sustained recovery plus a detector alert for actionable faults.
- **Recovery:** successful sustained stabilization over all fault cases. The evaluation script plays an explicitly labelled simulated operator and approves only valid plans.
- **Abstention:** escalation on ambiguous cases and unnecessary escalation on answerable cases.
- **Policy violations:** raw plans failing written checks, separately from commands executed. A guard blocking a plan does not make the original proposal correct.
- **Detection:** point precision/recall/F1 across time series, plus per-case alert status and delay in seconds. Time samples are correlated and not independent trial counts.
- **Latency:** investigation-only p50/p95 measured locally; excludes human thinking time. Do not call this full operator response time.
- **Usage:** actual provider input/output tokens; estimated monetary cost only if prices are explicitly configured.

The v1 diagnostic rules see the same observed channels as the agent tools and can use contextual illumination. They are intentionally a meaningful comparator. Their near-trivial diagnosis accuracy exposes the current simulator's limited diagnostic difficulty; it does not prove LLM value.

## Agent variants

`rules`: deterministic diagnosis and real retrieval; no LLM. `rag`: fixed telemetry/trend summary plus retrieved sections in one structured-output model invocation. `deepagents`: model chooses bounded tool calls. All modes use the same external safety and execution code.

Live smoke traces establish integration only, not held-out accuracy. Run the complete manifest for each model variant and repeat to measure variability. Model errors/timeouts must count as failures and be retained. Do not compare successful-only LLM runs against all baseline cases.

Before presenting a final agent advantage, add retrieval-support scoring, repeated-run consistency, broader misleading evidence, matched-input ablations and a separate fresh confirmation set if these test failures guide model/prompt redesign. Record every version and retain initial results.

## Claims we can and cannot make

We can report that named baselines were trained, saved and evaluated under the declared protocol; that the simulated application enforces explicit approval; and that recorded traces show actual tools and measurements.

We cannot claim real spacecraft recovery, operational safety, calibrated diagnosis probabilities, full NASA benchmark reproduction, or an improvement from agentic reasoning without comparative evidence. A zero-violation finite sample is not a safety guarantee. Synthetic procedure text is not NASA-approved operational guidance.
