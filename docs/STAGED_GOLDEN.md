# Expanded golden development evaluation

Benchmarks opens **All scenarios development · 582 cases** by default. The set
combines 70 Original cases, 12 Battery cases, and 500 new configurations. Select
the 400-case Rules stage, the 100-case comparison, or a focused scenario view to
inspect those results. Focused views reuse their parent’s case IDs and labels.
References passed automated validation and await independent human review.

Version v4 corrects the stage overlap and effective duplicates found in v3.
The generator ignores seed, noise, and knobs inactive for a given fault when
checking physical configuration families. It records accepted strata and
preflight rejections in `benchmarks/golden_generation_v4_coverage.json`.

```sh
.venv/bin/python -B -m scripts.build_500
.venv/bin/python -B -m scripts.evaluate_staged
.venv/bin/python -B -m scripts.evaluate_staged --paid
```

The runner evaluates the 400 Rules cases first, followed by the Rules comparison
and inherited cases. It exports the full Rules report and projects its results
into the focused views. The optional paid phase checks provider access and
evaluates RAG and Deep Agents on the same 100 cases as Rules. It uses one worker.

The SQLite journal in the report directory tracks attempts by run identity,
case, and mode. It skips recorded attempts on resume. A crash after a trial is
claimed is recorded as an interrupted attempt to avoid submitting the same
paid request twice. The dashboard shows attempted and planned counts separately.
A blocked quota check contributes no evaluation attempts. Keep the journal to
resume a run. Manifest, model, source, corpus, detector, or relevant configuration
changes start a new run identity.
