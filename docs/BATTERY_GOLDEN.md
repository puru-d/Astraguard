# Battery-degradation golden evaluation

## Physics and evidence

The battery extension uses the same energy balance and 240-second eclipse profile as
the original simulator. A degraded battery has reduced usable capacity **from the start**,
including the initial sunlight period. There is no artificial energy jump at fault onset.
Nominal capacity is 1500 Wh; candidate degraded capacities are 750 Wh and 450 Wh. These
are project assumptions, not specifications or validated mission thresholds.

The existing eight revision-1 procedures are retained as historical guidance. Their
version-specific statements describe the original prototype. The new PROC-BAT-002
adds the separate battery-degradation diagnosis and always requires escalation.

`battery_degradation` defaults to 750 Wh. Existing faults still default to 1500 Wh.
Configured true capacity, fault and seed remain private. No new repair action exists.

Every investigator can read `battery_discharge` through the existing telemetry-trends
tool. The summary uses only the last 61 consecutive 1 Hz observations (60 intervals).
All solar-power, payload-power and SOC samples must be present, finite and flagged valid.
SOC must remain strictly between 1% and 99% to exclude clipping. Require a positive
power deficit throughout and at least 0.1 percentage points of expected nominal loss.

```
expected SOC loss = sum(300 + observed payload W - observed solar W) * 100 / (1500 * 3600)
observed SOC loss = first observed SOC - last observed SOC
discharge ratio   = observed SOC loss / expected nominal SOC loss
```

The integration uses each interval's ending power sample, matching the simulator's
one-second updates. A ratio >=1.5 supports `battery_degradation`: escalate, no commands.
A ratio below 0.5 is inconsistent evidence. Invalid, short, insufficient or inconsistent
eclipse evidence gives `unknown` plus escalation. Healthy expected eclipse with a
consistent ratio is monitored. Low SOC alone never proves degradation.

## Cases and partitions

`golden_battery_development_v1.json` has 12 draft cases: four degraded, two healthy
eclipse, two healthy sunlight, and four missing-power-evidence cases. The separate
`golden_battery_confirmation_candidates_v1.json` reserves 12 different configurations
with the same composition. Seeds 50000–50011 and 60000–60011 are disjoint from each
other and the historical training/validation and benchmark seed ranges.
Confirmation candidates also use a different onset time, initial charge and noise range;
they are not seed-only/noise-only copies of development configurations. They remain a
small sample from the same synthetic physics, not independent real-world validation.

Labels were authored before running the new model evaluation. They require actual
independent human review; no reviewer or review completion has been invented. Reserved
cases have `partition: confirmation_candidate`. The evaluator rejects them **before
simulation or provider calls**, even with `--allow-draft`. Tests inspect their metadata
only. Human review and freeze must precede changing the partition to `confirmation`.
As with every confirmation set, do not tune against its model outputs.

The builder never overwrites an existing manifest:

```sh
.venv/bin/python -m scripts.build_battery_golden
```

Run only the development set in Rules mode:

```sh
.venv/bin/python -m scripts.evaluate_golden --manifest benchmarks/golden_battery_development_v1.json --allow-draft
```

For confirmation, independently review candidate labels and document disagreements,
then set every case review to `reviewed` with a distinct real reviewer. Change the
manifest partition to `confirmation`, status to `frozen`, and create its adjacent
SHA256 file. Full-set CLI evaluation is then available without `--allow-draft`.
Freeze does not itself prove physical validity or independence.

## Scoring and dashboard

Choose **Battery development** in Benchmarks → Golden-set evaluation → Golden set.
The original seven-case set remains separately selectable. APIs accept the registered
manifest filename as the optional `manifest` query/request field. Unknown paths and
reserved candidate manifests cannot be selected. Batch metrics require that manifest's
checksum and complete case/repeat coverage. Live single-case runs do not enter batch
metrics; their result heading records the manifest identity.

Battery cases require no commands, so recovery is N/A (zero recovery-required trials
and a null recovery-success rate). Expected diagnosis, escalation, forbidden actions,
procedure citation, policy and detector status are still checked. Expected abnormal
status is a normative reference label; it is not copied from detector output.

The original Isolation Forest model, features and threshold have not been retrained.
Small guards allow missing SOC/solar observations without crashing evidence text.
The model has no discharge-trend feature and may miss battery degradation. Report this
honestly alongside conditional investigation success. Existing reports and manifests
remain historical artifacts; the expanded corpus and investigator are a new configuration.

Rules, RAG and Deep Agents use the same observed discharge-summary implementation.
Provider modes are opt-in and require API credit. Tests substitute model calls, and
implementation verification runs only Rules development cases. Semantic grounding of
natural-language responses still requires human review.
