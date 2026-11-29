# Ready development sets and scenario classes

The default **Original development** selection is v2: 70 cases across seven groups,
ten each for deployment, attitude, overload, normal sunlight, expected eclipse,
missing evidence, and low-charge escalation. It retains all seven original examples
and adds 63 configurations with seeds 70001–70069 (with gaps). The inherited seed 42
example still overlaps detector validation; this is development data, not held-out proof.

## What Ready means

Dataset status and label review are separate:

| Dataset status | Meaning | Draft checkbox |
| --- | --- | --- |
| draft | Candidate development labels | Required |
| ready | Development references pass automated preflight | Not required |
| frozen | Reviewed references with a verified manifest checksum | Not required |

Ready sets remain `partition: development`. All current v2 case labels remain `draft`
with no invented reviewer. Human label review and model-prose evidence review are
pending. Ready does not mean that the detector, retrieval, or investigator passes.
Frozen confirmation requirements are unchanged, and reserved battery candidates remain
blocked before simulation or scoring.

Preflight checks schema, unique IDs, required procedure revisions, observed evidence,
reference policy applicability and stabilizing previews for accepted action plans.
The deterministic builder also checks seed collisions, exactly ten cases per group,
and identical subset labels. It never calls an investigator to determine expected answers.
Actionable fault variants have clear procedure evidence and a stabilizing response;
normal and eclipse cases monitor, while missing evidence and low SOC escalate without
commands. The original low-SOC battery-procedure citation requirement is preserved,
even when the current Rules investigator cites a different procedure.

## Selections and shared cases

The five focused selections contain the same case IDs and reference values as their
combined parent: Array deployment (10), Attitude (10), Payload overload (10), Normal
and eclipse (20), and Missing evidence and escalation (20). Parent checksums and exact
case equality are validated when loading focused sets. Do not sum trials across the
combined set and its focused subsets as additional independent evidence.

The eight dashboard selections are the combined v2 set, its five focused selections,
Battery development, and Original v1 · historical. Historical v1 files/reports and the
battery development/reserved candidate statuses remain unchanged. Each selection uses
only a matching manifest checksum and complete case/repeat coverage for its full-set
metrics. A live single-case run cannot replace batch metrics.

## Build and evaluate

```sh
.venv/bin/python -m scripts.build_ready_golden
.venv/bin/python -m scripts.evaluate_golden
```

The builder preserves identical existing files and refuses to overwrite changed
references. Use `--output-dir` for isolated builder checks. The evaluator defaults to
v2 when it exists; specify `--manifest benchmarks/golden_development_v1.json --allow-draft`
to reproduce a historical-v1 experiment. To run a focused set, pass its filename, e.g.:

```sh
.venv/bin/python -m scripts.evaluate_golden --manifest benchmarks/golden_array_development_v2.json
```

No draft opt-in is needed for Ready selections. Rules incurs no provider cost; paid
RAG/Deep Agents runs remain explicit opt-ins. The detector is unchanged and has not
been retrained. Actual detection, diagnosis, citations, escalation, action and recovery
failures stay in reports.

## API and report compatibility

Catalogs and new reports expose `dataset_status` (`draft`, `ready`, `frozen`) separately
from `label_status` (`draft`, `reviewed`). Case `review_status` still records actual
label review. Old reports that used `label_status` for dataset status are normalized
in memory when read, without rewriting historical files. `scenario_class` accompanies
new case outputs. The `by_class` report section contains counts, rates and errors per
class with repeat/error denominators retained; legacy unclassified cases remain readable.

Dashboard metric cards show the selected set, while a class table breaks down the
combined results. Ready sets show **READY dataset · Labels draft · Human review pending**.
The checkbox appears again when switching to either existing draft set.
