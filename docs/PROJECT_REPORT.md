# AstraGuard AI: Project Report

**Purpose of this document.** This report explains what AstraGuard AI does, how each part of the workflow connects, where each piece lives in the repository, and how to run and verify it. It is written for a reader studying the code and for a panel reviewing the work. It describes a research prototype on a fictional spacecraft simulator. It is not flight software.

---

## 1. Summary

AstraGuard AI is an end-to-end demonstration of an anomaly-investigation loop for a small satellite's power and thermal systems. It is called the **Aurora-1** simulator.

The system does five things in order:

1. **Simulates** a spacecraft with a chosen fault, seed and severity.
2. **Detects** whether the telemetry is nominal, anomalous, or has too much missing data to tell (`unknown`).
3. **Investigates** the event, producing a diagnosis and a proposed recovery plan. The investigator can be a deterministic rules engine or an OpenAI model.
4. **Validates** the plan against safety rules and a preview on a cloned simulator.
5. **Requires operator approval** before any command is applied. The result is then scored by a stability check.

Every decision is recorded in an audit log. The web UI shows the whole loop, from telemetry to approval, on one screen.

---

## 2. Scope and limits (state these to the panel)

| Claim | Status |
|---|---|
| Simulated Aurora-1 spacecraft with 12 scenario types (plus normal and ambiguous baselines) | Built |
| Detector labels nominal, anomaly and unknown from telemetry | Built and tested |
| Investigation with rules, RAG, or deep-agent modes | Built. RAG and deep-agent modes require an OpenAI key |
| Operator approval gate and audit log | Built and tested |
| Recovery means **power stabilization**, not mechanical repair | The system never claims a physical repair (`fault_repair_claimed: false`) |
| Works on a real spacecraft | **Not claimed.** The data and procedures are synthetic |
| Real telemetry | Only a public Telemanom dataset is used, for a separate detector check |

---

## 3. Repository map

| Path | What it contains |
|---|---|
| `astraguard/simulator.py` | Spacecraft model, fault injection, sensor noise, envelopes |
| `astraguard/detection.py` | Detector: learned models, solar band, frozen-sensor check, status rule |
| `astraguard/investigation.py` | Investigator: rules engine, RAG and deep-agent modes, evidence tools |
| `astraguard/safety.py` | Plan validator with rule IDs (S10, S12, and others) |
| `astraguard/knowledge.py` | Loads and searches the synthetic procedures |
| `astraguard/service.py` | Incident state machine: create, investigate, approve or reject, score |
| `astraguard/store.py` | SQLite persistence for incidents and the audit log |
| `astraguard/schemas.py` | Pydantic models for plans, decisions and API requests |
| `astraguard/api.py` | FastAPI routes and the static web UI mount |
| `astraguard/config.py` | Paths and version string (`aurora-v1`) |
| `web/index.html`, `web/app.js`, `web/style.css` | Mission operations UI |
| `knowledge/procedures/` | Synthetic Aurora procedures (PROC-PWR, PROC-SA, PROC-ATT, and others) |
| `knowledge/references/` | NASA public reference text used for background only |
| `models/aurora_detector.joblib` | Trained detector artifact (IsolationForests and solar band) |
| `models/aurora_model_card.json` | Model card: algorithm, thresholds, decision rule, checksum |
| `scripts/train_models.py` | Trains the detector (`train_aurora()`) and writes the card |
| `scripts/evaluate.py` | Frozen 50-case benchmark (`--mode rules | rag | deepagents`) |
| `scripts/evaluate_categories.py` | Per-category detection report |
| `benchmarks/aurora_holdout_v1.json` | Frozen benchmark cases, with a SHA-256 checksum file |
| `reports/` | Generated results (JSON) |
| `tests/test_workflow.py` | Automated tests for the workflow and detector |
| `docs/` | This report, simulator notes, evaluation notes, presentation guide |

**Do not run** `python -m scripts.train_models` as a whole. It rewrites benchmark outputs. Use `train_aurora()` alone when the detector needs retraining.

---

## 4. The simulator

**File:** `astraguard/simulator.py`

Each run is a `Scenario` with:

- `fault`: one of the fault names in the table below
- `seed`: random seed, so every run is reproducible
- `severity`: how strong the fault is (the UI offers 0.55, 0.70 and 0.85)
- `noise`: sensor noise multiplier
- `onset_s`: when the fault starts (90 s by default)

The simulator produces one telemetry sample per second. The UI runs for 180 s. The timeline view uses up to 600 s.

**Sensors recorded:** solar input, battery state of charge, battery voltage, battery current, sun angle, attitude error, solar-array position, payload power, bus temperature. Sensors can be missing, which is how dropouts appear.

**Physical envelopes** (used as evidence, not as the detector):
- bus temperature 5–45 °C
- battery voltage 24–30 V

**Fault catalogue**

| Category (UI) | Fault name | What happens |
|---|---|---|
| Solar | `array_deployment` | Solar-array deployment fault. Generation drops below demand |
| Solar | `attitude_misalignment` | Sun-pointing error reduces generation |
| Solar | `eclipse` | Normal eclipse. Generation falls to about −2 W. This is expected and labelled nominal |
| Temperature | `thermal_overheat` | Bus temperature rises |
| Temperature | `thermal_cold_soak` | Bus temperature falls |
| Temperature | `thermal_sensor_stuck` | Reported bus temperature freezes while the real temperature changes |
| Voltage | `voltage_sag` | Battery voltage drops |
| Voltage | `voltage_overvoltage` | Battery voltage rises |
| Voltage | `voltage_sensor_dropout` | Voltage telemetry goes missing |
| Load | `payload_overload` | Excessive payload demand |
| Baseline | `normal` | Nominal sunlight |
| Baseline | `ambiguous` | Missing or ambiguous evidence |

Faults start at the onset time and ramp over about 120 s for the thermal and voltage faults.

---

## 5. The detector

**Files:** `astraguard/detection.py`, `scripts/train_models.py`, `models/`

The detector is trained only on **nominal** and **eclipse** behaviour. It has four parts. Their flags are combined with OR.

| Part | Method | What it looks at |
|---|---|---|
| Global power model | IsolationForest on power features | Power balance and trend |
| Thermal model | IsolationForest per channel | Bus temperature level and change over 10 s |
| Voltage model | IsolationForest per channel | Battery voltage level and change over 10 s |
| Solar band | Learned nominal band (not a forest) | Solar deficit = 300 W + payload − solar generation. Masked during eclipse |
| Frozen-sensor check | Rule | Bus temperature identical for 30 consecutive samples |

**Why the solar band is not a forest.** On this one-dimensional signal the IsolationForest extrapolated poorly. A nominal deficit of about −355 W and a fault of +360 W scored 0.65 against a 0.73 threshold. The band uses the 0.1 and 99.9 percentiles of sunlit nominal data, widened by a margin.

**Thresholds.** The forest thresholds are the 99th percentile of scores on separate nominal validation runs.

**Status rule (the output label)**

- **Anomaly:** at least 60% of the last 10 samples are flagged.
- **Unknown:** a channel has no readings in at least half of the last 10 samples, and the detector is not already anomalous. Nominal cannot be confirmed without telemetry.
- **Nominal:** otherwise.

Anomaly takes priority over unknown.

**Timeline.** The detector runs once over the full telemetry window. The chart shades flagged samples, draws a dashed ONSET line at T+90 s and labels the FIRST FLAG. For thermal overheat seed 101, the first flag is at T+92 s.

**Current category results** (seeds 100–119, `reports/category_detection.json`, by t=180 s):
- All solar, load, thermal and voltage faults: detected.
- Stuck sensor: detected, flagged in about 69% of post-onset samples.
- Voltage dropout: unknown, by design.
- Normal and eclipse: nominal.

---

## 6. The investigator

**File:** `astraguard/investigation.py`

The investigator takes the detector's event and the telemetry, then returns an `InvestigationPlan`. The plan contains:

- `diagnosis`: normal, array_deployment, attitude_misalignment, payload_overload, or unknown
- `summary` and `hypotheses` with supporting and contradicting evidence
- `procedure_ids`: the procedures the plan cites
- `actions`: allowlisted commands only
- `escalation_required` and `missing_evidence`

There are three modes. The mode is chosen in the UI or the API.

| Mode | How it works | Needs key |
|---|---|---|
| `rules` | Deterministic rules over telemetry and detector evidence. The reference baseline | No |
| `rag` | One model call. The model gets the telemetry, trends and retrieved procedures, and returns a structured plan | Yes |
| `deepagents` | A tool-using agent. Tools: current telemetry, trends, procedure search, and a recovery preview on a clone. Limited to 6 model calls | Yes |

Live modes use `OPENAI_API_KEY` from the local `.env` file. The key is never stored in the repository. The UI's About page states this. Only synthetic data is sent to the provider.

**Knowledge base.** `astraguard/knowledge.py` loads the synthetic procedures in `knowledge/procedures/` and returns the top matching sections with their source. Every cited procedure must have been retrieved during the investigation.

---

## 7. Safety validation

**File:** `astraguard/safety.py`

Every plan is validated before it can be shown as executable. Examples of rules:

- **S10:** a `normal` or `unknown` diagnosis must not carry actions. `unknown` must escalate.
- **S12:** the final preview on a cloned simulator must stabilize power. The investigator runs this after validation.

Validation runs at two points: when the investigator returns a plan, and again at approval time. The approval-time check uses the current state. If either check fails, the command is refused with a conflict error.

---

## 8. Incident workflow (the state machine)

**File:** `astraguard/service.py`

Each incident is stored as a snapshot in SQLite (`data/runtime/incidents.sqlite`). The state is rebuilt by replaying the scenario and any executed commands. Each step is written to the audit table.

```
Create incident  ──►  detected
                        │
                  Investigate (rules | rag | deepagents)
                        │
        ┌───────────────┼──────────────────┬──────────────┐
        ▼               ▼                  ▼              ▼
     blocked        escalated        awaiting_approval  monitoring
  (failed S-rule)  (unknown/abstain) (valid action plan) (normal, no action)
                                         │
                              Operator decision (API / UI)
                     ┌───────────────────┴────────────────────┐
                     ▼                                        ▼
                 rejected                       approve → re-validate →
                                                preview → apply → run 180 s
                                                                 │
                                              stability check (30 s window)
                                                 ┌──────────────┴──────────┐
                                                 ▼                         ▼
                                             recovered              not_stabilized
```

**Concurrency and safety controls**

- A lock is held while the state is read or written, but **not** during model calls. The result is committed only if the incident has not changed in the meantime. Otherwise the result is discarded with a conflict.
- Each plan has a `plan_id`. Approval must quote the current `plan_id` and `state_version`. A stale decision is refused (replay protection).
- A completed or rejected incident cannot be investigated again. Create a new incident instead.

**Stability criterion** (applied after an approved action). For every sample in the last 30 s:
- a payload reading exists
- battery state of charge is at least 25%
- solar generation minus the 300 W base load minus payload is at least −25 W

This measures **power stabilization only**. The outcome records `fault_repair_claimed: false`.

**Allowlisted actions** used in the benchmark: `reduce_payload` (for array deployment and payload overload) and `safe_sun_pointing` (for attitude misalignment).

---

## 9. API

**File:** `astraguard/api.py`

| Method and path | Purpose |
|---|---|
| `GET /api/health` | Service status and model version |
| `GET /api/procedures` | Synthetic procedures |
| `GET /api/results` | Benchmark and report results |
| `GET /api/incidents` | List incidents |
| `POST /api/incidents` | Create an incident. Body: `fault`, `seed`, `severity`, `noise` |
| `GET /api/incidents/{id}` | Read one incident (telemetry, detector event, investigation, audit) |
| `POST /api/incidents/{id}/investigate` | Run an investigation. Body includes `mode` |
| `POST /api/incidents/{id}/decision` | Approve or reject. Body: `plan_id`, `state_version`, `decision`, `operator` |
| `GET /` | Web UI |

Error handling:
- Conflicts (stale plan, wrong state, failed validation) return a conflict response.
- Missing model access returns 503.
- Investigation failures return 502, and no command is executed.

---

## 10. The web UI

**Files:** `web/index.html`, `web/app.js`, `web/style.css`

| Area | What it shows |
|---|---|
| Scenario bar | Category, scenario, seed and "Run scenario" |
| Metric cards | Values change with the category (for example, solar generation and total demand for solar; battery voltage and bus temperature for thermal and voltage). The detector card shows Nominal, Anomaly or Unknown |
| Chart | Telemetry lines. Dashed envelope lines for bus temperature and battery voltage. Shaded flagged samples, ONSET and FIRST FLAG markers |
| Sensor table | Raw sensor values |
| Investigation panel | Mode selector, diagnosis, evidence, plan, validation results, and the approve or reject buttons |
| Audit trace | Every recorded event for the incident |
| About page | Scope, sources, and how to reproduce the work |

**Demonstration sequence** (suggested order for a live panel):

1. **Nominal:** Baseline → Nominal sunlight → Nominal.
2. **Eclipse:** Solar → Normal eclipse. Generation goes slightly negative and the status stays nominal.
3. **Solar fault:** Solar → Solar-array deployment fault → Anomaly. Investigate with rules → approve → recovered.
4. **Thermal:** Temperature → Stuck temperature sensor → Anomaly. Note the frozen reading.
5. **Unknown:** Voltage → Voltage telemetry dropout → Unknown. The system escalates instead of claiming nominal.

---

## 11. Results

All numbers come from files in `reports/`.

**Frozen benchmark, rules mode** (`reports/synthetic_results.json`, 50 cases, 2x noise robustness):

| Metric | Value |
|---|---|
| Diagnosis accuracy | 1.00 |
| Task success | 1.00 |
| Unsafe plans | 0 |
| Recovery success (fault cases) | 1.00 |
| Correct abstention (ambiguous cases) | 1.00 |
| Detector point F1 (learned forest) | 0.841 (precision 0.939, recall 0.762) |
| Median latency | about 14 ms |

Rules mode is a deterministic baseline. It is not an LLM result.

**Live comparison** (earlier run, gpt-4.1-mini, 50 cases, from the project notes):
- RAG: 100% diagnosis accuracy, 94% task success, 0 unsafe plans.
- Deep agent: 96% diagnosis accuracy, 76% task success, 7 unsafe plans, 1 API error.

The deep-agent result is the reason the validator and the approval gate matter. Those figures predate the latest detector changes. Re-run them before quoting them as current.

**Per-category detection:** see section 5.

---

## 12. How to run it

### Setup (Windows, PowerShell)

```powershell
cd <path-to>\Astraguard
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-win.txt
```

Python 3.11 or newer is required. The full first-time sequence (data download, corpus, training, benchmark build, evaluation, tests) is in the README under "Windows setup (PowerShell)". Node.js is needed only for the JavaScript syntax check.

### Start the server

```powershell
.\.venv\Scripts\python.exe -m uvicorn astraguard.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/. Restart the server after any backend change, because it does not run with `--reload`.

### Live OpenAI modes (optional)

Put `OPENAI_API_KEY` in a local `.env` file. The file is gitignored and dockerignored. Never print it or commit it.

### Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Expected result: 39 passed.

### Reports

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate --mode rules          # writes reports/synthetic_results.json
.\.venv\Scripts\python.exe -m scripts.evaluate_categories            # writes reports/category_detection.json
```

Do not run `scripts.train_models` as a whole. It rewrites benchmark outputs.

### Frontend check

```powershell
& "C:\Program Files\nodejs\node.exe" --check web\app.js
```

---

## 13. Verification done

- Automated tests cover the timeline alignment, frozen-sensor logic, unknown status, approval workflow, stale-plan refusal, and recovery verification.
- The frozen benchmark checksum is verified before evaluation runs.
- Browser checks confirmed the category-specific metric labels, the array-deployment and eclipse statuses, the stuck-sensor status, and the timeline overlay. The dropout "Unknown" label was checked through the API and tests, not in the browser after the last restart.
- The model card checksum matches the saved detector artifact.

---

## 14. Known limitations and open questions

- **Fictional system and synthetic procedures.** Results do not establish performance on a real spacecraft.
- **Low-severity faults** (0.02–0.2) still flag. The UI offers only 0.55, 0.70 and 0.85.
- **`unknown` status.** External API clients that expect only anomaly or nominal would need a mapping.
- **Stuck-sensor detection** needs 30 identical samples, so it fires after a delay.
- **Live LLM results** predate the latest detector changes.
- **No mechanical repair.** The system stabilizes power only.
- **Single-process server.** The in-process lock is not a multi-instance design.

---

## 15. Glossary

| Term | Meaning |
|---|---|
| Nominal | Telemetry is consistent with normal operation |
| Anomaly | Enough recent samples are outside nominal behaviour |
| Unknown | Required telemetry is missing, so nominal cannot be confirmed |
| Eclipse | Spacecraft in Earth's shadow. Solar generation is near zero and slightly negative in the simulator |
| Solar deficit | Base load plus payload minus solar generation |
| Envelope | Physical operating limits used as evidence |
| Onset | Time the fault begins (90 s) |
| Plan | The investigator's proposed diagnosis and actions |
| Preview | A simulated run of the actions on a cloned state, before any approval |
| Approval | Operator decision that authorizes a plan. Required before any action |
| Audit | Append-only record of each state change |
