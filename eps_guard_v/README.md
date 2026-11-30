# EPS Guard

Anomaly detection, fault attribution and evidence-backed fix suggestions for CubeSat
electrical power system (EPS) telemetry.

Data: Kyutech BIRDS on-orbit EPS dataset (NepaliSat-1, Raavana-1, Uguisu = BIRDS-3;
Tsuru = BIRDS-4). Data in Brief 45 (2022) 108697, doi:10.1016/j.dib.2022.108697.

## Quick start

```bash
python3 -m venv --system-site-packages .venv      # reuses Anaconda's pandas/plotly/streamlit
.venv/bin/pip install --no-build-isolation --no-deps -e .
.venv/bin/eps-guard build                          # raw/*.xlsx -> data/processed/*.parquet
.venv/bin/eps-guard detect                         # rule engine -> events / per-sample flags
.venv/bin/eps-guard evaluate --sweep               # known-fault recall, false alarms, threshold sweep
.venv/bin/eps-guard inject --tune                  # fault-injection benchmark (+ band tuning on train runs)
.venv/bin/eps-guard ml                             # train/tune/compare ML detectors, re-run detect (hybrid)
.venv/bin/eps-guard incidents                      # diagnosed incidents + evidence packages (also run by detect)
.venv/bin/eps-guard scorecard                      # 5-min verdicts (normal / eclipse / anomaly) + scores
.venv/bin/eps-guard live                           # replay test runs live, measure time to alarm
.venv/bin/eps-guard kb                             # build the knowledge index, evaluate retrieval
.venv/bin/eps-guard advise [--incident INC0002]    # suggested fix with cited sources (Claude or offline)
.venv/bin/python -m streamlit run app/streamlit_app.py
.venv/bin/python -m pytest -q
```

For the notebooks, select the `.venv` interpreter as the kernel.

## Layout

```
config/eps.yaml        thresholds, satellite metadata, known faults, suspect captures
src/eps_guard/
  schema.py            canonical channel names (py_voltage_v, battery_current_ma, ...)
  loader.py            workbooks -> one tidy table (raw hex is the source of truth)
  quality.py           telemetry-integrity flags; bad values masked to NaN
  features.py          eclipse context, power, battery mode, rates
  summary.py           one row per capture
  stats.py             healthy baseline + robust per-regime thresholds (EDA view)
  thresholds.py        learned band limits per satellite x illumination x channel
  rules.py             rule engine: rules, debounce, events, de-duplication
  faults.py            fault catalogue lookup (config/faults.yaml)
  evaluate.py          weak-label recall, false-alarm proxy, sweep
  inject.py            fault scenarios with ground truth, clean pool, train/test split
  benchmark.py         detector-agnostic scoring: recall, precision, attribution, delay
  ml.py                physics-aware features; Isolation Forest, PCA, virtual-sensor detectors
  ml_benchmark.py      train on clean captures, tune on train runs, compare on test runs
  incidents.py         group events into incidents, evidence checks, confidence, likely cause
  verdict.py           5-minute window verdicts and the detection scorecard
  demo.py              "Try a fault": insert, detect, diagnose, suggest in one call
  live.py              live replay with confirmation before alarm, response states; time-to-alarm benchmark
  response.py          who responds (on board vs ground operator) and the simulated fix
  ground.py            ground-operator tickets: diagnosis and suggestion at the alarm, status
  assumptions.py       every assumption, by pipeline stage (feeds the Assumptions page)
  columns.py           data dictionary: every processed column, how it is made and why
  rule_docs.py         the 11 rules in plain words + the healthy-data evidence behind each limit
  report.py            presentation metrics: per-model run/window scores, ablation, per rule
  kb.py                knowledge base: ingest/chunk markdown, catalogue, PDFs; BM25 + fault-tag retrieval
  context.py           orbit/eclipse context: eclipse fraction vs fleet, solar/lunar eclipse calendar
  advisor.py           suggested fix: Claude (structured outputs, cached system prompt) or offline
knowledge/             authored notes, generated fleet facts, your external documents
  viz.py               Plotly figures shared by notebooks and app
  pipeline.py, cli.py  `eps-guard build`
notebooks/01_eda.ipynb exploratory analysis
app/streamlit_app.py   web explorer
tests/                 unit + real-data integration tests
```

## Processed tables (`data/processed/`)

| File | Content |
|---|---|
| `telemetry.parquet` | one row per sample: identity, 18 clean channels, quality flags, derived columns |
| `raw.parquet` | raw hex codes + original (unmasked) engineering values |
| `orbits.parquet` / `.csv` | one row per capture: eclipse, battery, quality summary |
| `thresholds_eda.csv` | median ± k·σ(MAD) and 0.1/99.9 % quantiles per channel × sunlit/eclipse |
| `thresholds.csv` | band limits used by the rule engine (per satellite, fleet fallback `*`) |
| `events.parquet` / `.csv` | one row per rule event: fault type, severity, channel(s), time span, peak vs limit, message |
| `flags.parquet` | one row per sample: max severity, rules, fault types, channels |
| `rules_sweep.csv` | band-rule trade-off over k / margin / duration |

`data/processed/injected/` holds the Phase 3 benchmark: labelled injected telemetry
(`label`, `label_fault_type`, `label_channels`), `truth.parquet`, rule events, per-run and
per-scenario scores, `split.json` and `band_tuning.csv`.

## Rule engine (Phase 2)

| Rule | Fault type | Logic |
|---|---|---|
| `dead_panel` | panel_open_circuit | panel peak V < 2 V over a 10-min sunlit window while siblings reach ≥ 4 V |
| `degraded_panel` | panel_degradation | panel peak V < 0.8 × siblings' peak over the window |
| `stuck_sensor` | stuck_sensor | p95–p5 spread ≤ tolerance over 15 min of sunlight, above the dark level, while siblings swing |
| `battery_overcurrent` | battery_overcurrent_* | discharge > 700 mA (critical ≥ 1000 mA) or charge < −800 mA |
| `not_charging_in_sun` | charge_path_fault | sunlit, battery discharging > 100 mA and > 150 mA above the energy balance `eclipse load − 1.14 × panel supply` for ≥ 2 min |
| `battery_undervoltage` | battery_undervoltage | Vbat < 3.85 V (critical < 3.70 V) |
| `panel_over_temperature` | panel_over_temperature | panel > 55 °C (critical > 80 °C) |
| `battery_temperature` | battery_cold_charging / _over_temperature | charging below 0 °C, or > 40 °C |
| `eclipse_duration` / `no_eclipse` | extended_eclipse / no_eclipse_observed | eclipse > 38 min; no eclipse in ≥ 0.9 orbit (info) |
| `band` | out_of_family | outside learned per-satellite × regime band, not explained by a specific rule |

All limits live in `config/eps.yaml` (`rules:`); fault meanings and first checks in
`config/faults.yaml`. Current results: known faults 5/5 captures detected (~85 % of sunlit
samples covered), 0 generic band alarms on normal captures; remaining events are reviewed
candidates (NepaliSat +Z at 66 °C, Tsuru/Raavana discharge spikes with voltage sag).

Conventions: battery current is **negative when charging**. Panels are +Y, +X, −Z, −X, +Z
(no −Y solar panel). A "capture" (`orbit_id`) is one sheet, usually ~1 orbit; Tsuru 28 Mar
spans ~2 orbits.

## Fault-injection benchmark (Phase 3)

34 clean captures (NepaliSat + Tsuru, no known faults, no reviewed events) are split 20 train /
14 test by capture. Thresholds are learned without the test captures. Each scenario is
injected twice per capture (control once); everything goes through the normal quality +
feature pipeline.

| Scenario | What is injected | Held-out recall |
|---|---|---|
| open_circuit | panel V → 0, current stuck (0 / 4.66 / 18.64 mA) for the rest of the capture | 100 % |
| degradation | panel V capped at 2.6–3.4 V, current × 0.2–0.5 | 100 % |
| stuck_sensor | panel current or voltage frozen at a lit value for 20–35 min | 100 % |
| panel_overheat | panel temperature bump to 60–75 °C | 100 % |
| overcurrent_pulses | 3–7 pulses of 900–1300 mA in eclipse, Vbat sag | 100 % |
| charge_path_fault | battery discharges 150–300 mA in sunlight for 10–20 min | 100 % |
| deep_discharge | Vbat sinks 0.25–0.4 V through an eclipse | 100 % |
| extended_eclipse | panels stay dark until the eclipse lasts > 39 min | 100 % |
| battery_temp_drift *(subtle)* | Tbatt ramps +8–15 °C | 64 % |
| current_gain_error *(subtle)* | one panel current × 1.3–1.6 | 61 % |
| partial_solar_eclipse *(benign)* | all panel currents dim together by 30–80 % for 5–20 min | 0 false alarms |
| control *(benign)* | unchanged | 0 false alarms |

Overall (266 fault runs, 42 benign): recall 92 %, precision 100 %, correct channel named
100 %, median delay 8.5 min (window rules need ~10 min of sunlight). The band rule was
tuned on train runs (k = 4, margin 5 %, 60 s); tighter bands catch more subtle faults but
raise false alarms on 22–82 % of benign runs. Closing the subtle-fault gap is the job of
the ML detectors in Phase 4.

## ML detectors (Phase 4)

All ML detectors share 43 physics-aware features (panel values and 10-min peaks, panel
peak ratios, battery values and 5-min means, energy-balance residual
`Ibatt − (eclipse load − 1.14 × panel supply)`, battery-vs-panel thermal offset, orbit
context). They are trained on the 20 clean train captures only and tuned on train
injected runs (benign false-alarm rate ≤ 5 %, precision ≥ 90 %).

* **Isolation Forest**: global density on robust-scaled features.
* **PCA**: reconstruction error (linear autoencoder).
* **Virtual sensor**: one gradient-boosted model per channel predicts it from features
  that do not contain it; residuals are smoothed over ~5 min and scaled by each channel's
  99.9 % clean out-of-fold residual. The channel with the largest score is the attribution.

Held-out test runs:

| Detector | Recall | Subtle | Right channel | Precision | Benign runs alarmed |
|---|---|---|---|---|---|
| Rules | 92.1 % | 62.5 % | 100 % | 100 % | 0 % |
| **Rules + virtual sensor (hybrid, default)** | **94.0 %** | **71.4 %** | 98.4 % | 99.7 % | 2.4 % |
| Virtual sensor alone | 72.6 % | 41.1 % | 88.1 % | 97.8 % | 11.9 % |
| PCA alone | 50.8 % | 8.9 % | 90.4 % | 100 % | 0 % |
| Isolation Forest alone | 6.0 % | 7.1 % | 31 % | 45 % | 7.1 % |

On the real captures the hybrid adds **no** ML events on normal captures. Standalone ML is
weaker than the rules on every targeted fault; its value is as a second opinion for faults
no rule encodes (current-sensor gain error 61 % → 75 %). Limitation: individual panel
current sensors differ from the fleet energy-balance ratio by as much as a 30–60 % gain
error, so single-panel gain errors stay partly undetectable from this telemetry.
Toggle with `ml.enabled` in `config/eps.yaml`.

## Incidents and evidence packages (Phase 5)

`eps-guard detect` now also writes `data/processed/incidents/incidents.parquet` and
`incidents.jsonl`: one diagnosed **incident** per problem.

1. **Grouping**: events are linked when they share a channel, are causally related
   (overcurrent ↔ undervoltage, charge-path fault ↔ undervoltage, eclipse ↔ panel
   readings) or overlap with an ML event; symptoms of a hardware fault (dead/degraded panel,
   stuck sensor) join it across the whole capture.
2. **Evidence checks** automate the catalogue's first checks, each reported as supports /
   contradicts / neutral with numbers. Examples: is the face still lit (its temperature still swings
   with the others)? Is the current reading frozen? Does the voltage cap fit the loss of one series cell?
   Are the overcurrent pulses regular (sampling-aware)? Does the battery voltage sag and recover?
   Does it start at the same orbital phase in other captures? Is the battery at its charge limit?
   Is one hot face isolated?
3. **Confidence** is a transparent sum (rule specificity + supporting − contradicting
   checks + recurrence + corroborating events + severity), capped at 0.05–0.95. It is a
   heuristic, not a calibrated probability, and the breakdown is shown in the app.
4. **Likely cause** = the most specific cause hint from the checks; otherwise the
   catalogue's first cause. Each incident also carries fleet **recurrence** and a
   **retrieval query** for the RAG step.

Real-data diagnoses: RAAVANA +Y open circuit (face still lit → electrical fault, persistent
in 2/2 captures); UGUISU +Y degraded (peak 56 % of siblings → loss of one of two series
cells, 3/3 captures); RAAVANA discharge spikes at the same orbital phase in both captures
(→ scheduled operation); TSURU 24 Jan regular ~56 s pulse train (→ scheduled load);
NEPALISAT +Z at 66 °C while the other faces stay ≤ 12 °C (→ localized heating or
thermistor fault).

Validation on the 266 injected test faults: an incident is found for 92.1 % (= detector
recall); when found, the fault type and channel are right 100 % of the time; 1.21 events
collapse to 0.92 incidents per fault; benign runs produce no incidents. The likely-cause
match on injected faults is high partly by construction (the injector and the checks
encode the same physics), so the real-data diagnoses above are the more meaningful test.

## Suggested solutions with RAG (Phase 6)

For each incident the advisor retrieves sources, adds orbit context and writes a structured
recommendation: ranked root causes, immediate actions (lowest risk first), investigation
steps, monitoring triggers, operational impact and caveats. Every item cites the sources it
used ([S1], [S2], ...).

* **Knowledge base** (`knowledge/`, 33 passages): project-authored notes (EPS fault-handling
  handbook, BIRDS EPS system facts, eclipses and orbit geometry), one passage per fault type
  from `config/faults.yaml`, and fleet facts generated from the data. Add datasheets,
  procedures or handbooks (md/txt/pdf) to `knowledge/external/` and run `eps-guard kb`.
* **Retrieval**: BM25 (local, no model download) plus a boost for passages tagged with the
  incident's fault type; the catalogue entry is always included. On the 23 real incidents a
  matching handbook section is in the top 6 every time (a small, tagged corpus, so this mostly
  confirms the wiring).
* **Orbit context**: compares the capture's eclipse fraction with the fleet (beta-angle
  season) and checks the 2020–2021 solar and lunar eclipse calendar (a solar eclipse can dim
  all panels; a lunar eclipse cannot affect the EPS). Exact shadow timing from a TLE would
  need absolute capture times, which the dataset lacks; every context says so.
* **Generators**:
  * *Claude* (`claude-opus-5-5`, effort `high`, configurable under `advisor:`): structured
    outputs against `SOLUTION_SCHEMA`; a stable system prompt (rules, fleet facts, full fault
    catalogue) marked for prompt caching; server-side refusal fallback; typed error handling.
    Claude may cite only the ids it was given; unknown ids are removed and reported.
    Needs `ANTHROPIC_API_KEY` (or `ant auth login`). Note: the cached prefix is ~3k tokens
    today, which may be below the model's minimum cacheable length; caching starts paying off
    as the catalogue and facts grow.
  * *Offline*: deterministic from the evidence checks and the catalogue; commanding actions
    (power cycling, safe mode, load changes) are rated medium/high risk and marked as needing
    the mission's procedure and team approval.
* Each recommendation is saved with its sources in `data/processed/solutions/` and shown in
  the app's Incidents tab (Generate / Regenerate, sources, JSON download).


### Using Gemini (Google AI Studio) instead of Claude

Create a key in Google AI Studio and set it in the terminal you start the app from (the key stays
on your machine; never commit it):

```bash
export GEMINI_API_KEY="your-key"
```

With no Anthropic key set, `auto` then uses Gemini (`advisor.gemini_model`, default
`gemini-3.8-flash`); `advisor.writer: gemini` in `config/eps.yaml` forces it even when both keys
are set. Gemini gets the same instructions and sources as Claude and must answer in the same JSON
structure, which is checked before use; citations are validated the same way. If a call fails in
`auto` mode, the offline suggestion is used and the reason is shown under it. Only the incident
summary, evidence and retrieved passages are sent to Google, never the raw telemetry.

## The app

`.venv/bin/python -m streamlit run app/streamlit_app.py` opens a side menu with three sections
(pages have their own URLs, e.g. `/instant`, `/data`):

* **Live demo**: detection as the data arrives, and the person who handles the alarms.
  * **Instant detection** (opening page, at `/`): **▶ Start mission** plays a recording as a
    live mission at 1 second = 1 minute (a ~90-minute orbit takes ~90 s). Only data received so
    far is used; a problem is shown as *watching* first and becomes an **alarm** only once
    confirmed (the rule's minimum time and at least 2 consecutive readings). The responder is
    fixed by the problem and shown as a note: battery spikes, low battery voltage and battery
    temperature drift are fixed **on board** automatically (the operator gets a notification for
    information); everything else goes to the **ground operator**. The satellite never waits: an
    unhandled alarm stays up while the clock runs, and faults the operator fixes (overheating,
    frozen sensor, broken charge path) last until fixed. After the recording ends the page switches to a
    review with a slider. Includes time to alarm on all test runs (`eps-guard live`).
  * **Ground operator** (`/ground-operator`): the operator's inbox. A red badge on the menu entry
    (e.g. "Ground operator 🔴 1"), a pop-up and the sidebar mission clock announce each ticket. A
    ticket holds the diagnosis (likely cause, evidence checks, confidence) and the suggested fix
    with sources, both built only from the data received up to the alarm. The operator picks the
    command and the next ground pass (counted from now), then **sends the fix**, **mitigates**
    (hardware that can't be repaired) or **escalates**. The ticket closes as **Fixed** once the
    readings are normal for 3 updates in a row, with a with/without-fix chart; with **no response
    before the recording ends it closes as Not resolved**. Code: `src/eps_guard/ground.py`
    (tickets, diagnosis at the alarm), `live.replay_with_fix` (reuses the updates before the fix,
    so applying it takes about a second) and the mission clock in `app/ui.py`.
* **Results**: how well it works.
  * **Summary**: the key numbers for an opening slide, an ablation (what each part adds),
    limitations and next steps.
  * **Test results**: the final system on the 308 test runs (per fault type, 5-minute verdicts,
    live time to alarm, diagnosis and search), plus the real faults.
  * **Detection scorecard**, **Real recordings**, **Incidents & fixes**.
* **How we built it**: the **System map** (the whole project on one page: 13 steps of how we got here,
  the lettered system diagram, the testing loop, the live response, results and limits; regenerate
  with `.venv/bin/python docs/system_map/build_map.py`), links to each step and a glossary, then one
  page per step. Every step
  page uses the same template: *what we did* (numbered), *why*, *evidence* (charts and metrics),
  *output* (files), and *the assumptions made in that step*.
  1. **Data**: raw input, a dictionary of all 52 processed columns (18 from the workbooks, 34
     created, each with how and why) and the 33-column per-recording table, processing, one orbit.
  2. **Normal behaviour**: the sun/shadow rule, healthy distributions, the learned ranges.
  3. **Training & testing split**: the 20/14 split and why (plus the **Whole-orbit test**).
  4. **Detection rules**: all 11 rules with their exact conditions (read from the config), why each
     number, healthy-data charts behind each limit, per-rule results and the band-rule tuning.
  5. **ML models**: Isolation Forest, PCA and virtual sensors, alone and with the rules: recall,
     precision, F1, accuracy and false-alarm rate per run and per 5-minute window, a fault-type
     heatmap and the threshold tuning curves.
  6. **Diagnosis & evidence**, 7. **Knowledge base & solutions** (inventory of every source),
     8. **Live detection & response**.
  * **Assumptions (all)**: the full list of 74.

Metrics for these pages: `.venv/bin/eps-guard report` writes `data/processed/report/`
(`model_runs.csv`, `model_windows.csv`, `ablation.csv`, `rules.csv`).

Code: `app/streamlit_app.py` builds the menu; `app/ui.py` holds one function per page.

## Detection scorecard: normal, eclipse-related or anomaly

The app opens on the **Detection scorecard**. Every recording is cut into 5-minute windows
and each window gets one verdict:

* **Normal**: everything as expected.
* **Normal: eclipse-related**: looks unusual but is explained, either by Earth's shadow (most
  of the window in eclipse) or by all panels dimming together (a partial solar eclipse: 3-min
  panel supply below 65 % of the recording's sunlit median; healthy data never drops below
  ~71 %).
* **Anomaly**: a warning or critical detector event overlaps the window. Detected hardware
  faults (dead or degraded panel) stay active to the end of the recording, since in eclipse a
  dead panel looks like any dark panel.

Scores on the 14 held-out test recordings (6,410 windows, rules + ML):

| | |
|---|---|
| Eclipse-related windows wrongly flagged as anomaly | 0.2 % |
| Normal windows wrongly flagged as anomaly | 0.2 % |
| "Anomaly" verdicts that were real | 99.6 % |
| Windows with the right verdict | 83.1 % (92.4 % excluding the two subtle faults) |
| Anomaly windows caught | 62.5 % (81.6 % excluding the two subtle faults) |

Missed anomaly windows are mostly the subtle faults (sensor gain error, battery temperature
drift) and the first minutes of a fault before enough evidence builds up. Eclipse-related
windows called normal are mostly shallow partial solar eclipses. Eclipse truth comes from the
panels' physical signature in the unmodified recording, since the dataset has no independent
eclipse labels. The **Try a fault** tab shows the same verdict timeline for any inserted fault.

## Roadmap

1. ✅ Data loading, cleaning, readable schema, eclipse flag, EDA, explorer app
2. ✅ Rule engine from EDA thresholds, fault catalogue, weak-label evaluation, Anomalies view
3. ✅ Fault injection benchmark with held-out captures, band tuning, Evaluation view
4. ✅ ML detectors (Isolation Forest, PCA, virtual sensors), hybrid with rules, comparison view
5. ✅ Incidents: grouping, evidence checks, confidence, likely cause, recurrence, evidence packages
6. ✅ RAG knowledge base, orbit/eclipse context, Claude + offline fix suggestions with citations
7. Full web app
