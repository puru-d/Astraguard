# AstraGuard AI

A working local spacecraft anomaly-response lab with trained anomaly detectors, actual procedure retrieval, explicit operator approval, simulator recovery, persistent traces and reproducible baseline experiments.

**Current status:** the deterministic baseline completes the full loop. OpenAI fixed-context RAG and a bounded Deep Agents investigator have been exercised using the configured local key. The first 50-case comparison is complete. Both LLM modes diagnose most synthetic cases correctly (RAG 100%, Deep Agents 96%), but the deterministic baseline and RAG outperform Deep Agents on valid end-to-end response. That comparison predates the current detector changes, so re-run it before quoting new figures.

## Start here

For teammates cloning the shared repository, install Git LFS first so the original recordings and submission archive download correctly:

```sh
git lfs install
git clone https://github.com/puru-d/Astraguard.git
cd Astraguard
```

Then follow **Setup on macOS / Linux** or **Setup on Windows (PowerShell)** below, copy `.env.example` to `.env`, and add your own API key locally. The repository excludes `.env`, the virtual environment, runtime databases, caches, and nested Git metadata. Downloaded telemetry, saved models, experiment results, and original project documents are included.

Once the environment and trained artifacts exist, start the server:

macOS / Linux:

```sh
sh scripts/run_local.sh
```

Windows (PowerShell):

```powershell
.\.venv\Scripts\python.exe -m uvicorn astraguard.api:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. API documentation is at **http://127.0.0.1:8000/docs**.

Choose a category and scenario, click **Run scenario**, then **Investigate incident**. Review the retrieved procedure sections, policy results and recovery preview. Enter an operator name, then click **Approve & execute** or **Reject plan**. Approval executes only that plan and verifies sustained power stabilization from actual resulting telemetry.

### Scenario catalogue

| Category | Scenarios in the UI | What it tests |
| --- | --- | --- |
| Solar | Solar-array deployment fault, Sun-pointing misalignment, Normal eclipse | Power generation below demand; eclipse must stay nominal |
| Temperature | Bus overheating, Bus cold soak, Stuck temperature sensor | Thermal envelope (5–45 °C) and frozen telemetry |
| Voltage | Battery voltage sag, Battery overvoltage, Voltage telemetry dropout | Battery envelope (24–30 V) and missing telemetry |
| Load | Excessive payload demand | Demand above generation |
| Baseline | Nominal sunlight, Ambiguous / missing evidence | Expected nominal behaviour; escalation without a command |

Use **Ambiguous / missing evidence** to demonstrate escalation, or **Normal eclipse** to demonstrate monitoring without commanding a recovery. Full definitions and thresholds are in [docs/SIMULATOR.md](docs/SIMULATOR.md).

### How the detector labels a run

The detector reports one of three statuses for the latest 10 seconds of telemetry:

- **Anomaly**: at least 60% of those samples are flagged by a global model, a per-channel model, the solar band, or the frozen-sensor check.
- **Unknown · telemetry missing**: a channel has no readings in at least half of its recent window. Nominal cannot be confirmed, so the detector does not report it.
- **Nominal**: neither of the above applies.

A bus temperature that stays identical for 30 consecutive samples is flagged as a stuck sensor. Real telemetry carries sensor noise, so an identical run means the reading is not live. Eclipse is nominal by design: the solar channel is masked during eclipse, so low generation there is not flagged.

The chart runs for 180 s, and faults start at T+90 s (`ONSET`). Shaded columns mark the samples the detector flagged, and **FIRST FLAG** marks the first flagged sample after onset. A run therefore reads nominal before onset and turns anomalous after the fault begins. Dashed horizontal lines show the operating envelope (bus temperature 5–45 °C, battery voltage 24–30 V).

## Enable genuine OpenAI investigations

```sh
cp .env.example .env
```

Edit `.env` locally and set `OPENAI_API_KEY`. The default configurable model is `gpt-4.1-mini`; use a tool-capable model available to your account. Restart the server after changing the environment. Never put a key in chat, browser code, a report or source control.

The investigator menu has three independent modes:

- **Rules:** deterministic diagnostic baseline; real telemetry queries and retrieval, no LLM.
- **RAG:** OpenAI receives a fixed telemetry/trend summary and retrieved procedures, then returns a structured plan.
- **Deep Agents:** OpenAI chooses current-telemetry, trend, retrieval and sandbox-preview tool calls. No filesystem/shell tools or subagent delegation are exposed. It cannot approve or execute commands. Six model calls maximum, a 16-step graph limit, 30-second individual request timeouts and bounded output tokens.

Provider/model failures return explicit errors without substituting a fabricated answer. The code records actual usage metadata. Optional price variables enable cost estimation; otherwise cost is displayed as unestimated rather than zero.

## Setup on macOS / Linux

Python 3.11 or newer is required (on macOS, `python3.13` from Homebrew or python.org works). The saved detector, model card and feature schema are included in the repository, so a fresh clone does not need to retrain. Do not run the full `scripts.train_models` for a demo: it rewrites the public benchmark outputs.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
.venv/bin/python -m scripts.download_data
.venv/bin/python -m scripts.build_corpus
.venv/bin/python -m scripts.build_benchmark
.venv/bin/python -m scripts.evaluate --mode rules
.venv/bin/python -m pytest -q
sh scripts/run_local.sh
```

`requirements.lock.txt` records tested dependency versions; `pyproject.toml` describes direct dependencies. The prebuilt cryptography 45.0.7 wheel was used on macOS to avoid a native compilation failure.

Then open http://127.0.0.1:8000/. and set `OPENAI_API_KEY` only if you want live OpenAI investigations; the rules mode and simulator work without a key. Retraining the detector is not part of setup. To retrain only the Aurora detector, run `.venv/bin/python -c "from scripts.train_models import train_aurora; train_aurora()"`. The server runs without `--reload`, so restart it after changing backend code.

### Setup on Windows (PowerShell)

Requires Python 3.11 or newer (`py -3.13` or `python`). Node.js is only needed to syntax-check the browser code (`web/app.js`); the server does not use it.

```powershell
cd <path-to>\Astraguard
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-win.txt
.\.venv\Scripts\python.exe -m scripts.download_data
.\.venv\Scripts\python.exe -m scripts.build_corpus
.\.venv\Scripts\python.exe -m scripts.build_benchmark
.\.venv\Scripts\python.exe -m scripts.evaluate --mode rules
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn astraguard.api:app --host 127.0.0.1 --port 8000
```

Then open http://127.0.0.1:8000/. Copy `.env.example` to `.env` (`copy .env.example .env`) and set `OPENAI_API_KEY` only if you want live OpenAI investigations; the rules mode and simulator work without a key. Retraining the detector is not part of setup. To retrain only the Aurora detector, run `.\.venv\Scripts\python.exe -c "from scripts.train_models import train_aurora; train_aurora()"`.

If PowerShell blocks activation scripts, you do not need to activate the environment; the commands above call the venv's Python directly. The server runs without `--reload`, so restart it after changing backend code.

## What has actually been built

| Component | Implementation |
| --- | --- |
| Real telemetry | Six preselected SMAP/MSL Telemanom channels, official labels, mirrored arrays, hashes and provenance |
| Public-data models | Per-channel Isolation Forests with causal features and separate normal-training validation thresholds |
| Aurora model | Global nominal-state Isolation Forest plus per-channel models: thermal and voltage Isolation Forests, a solar-deficit nominal band (learned from sunlit data; eclipse is excluded, since low generation there is expected), and a frozen-sensor check; reports anomaly, nominal or unknown (missing telemetry); saved artifact, model card and feature schema |
| Simulator | 1 Hz seeded energy balance, solar, load, thermal and voltage faults, eclipse and missing-evidence context, noisy sensor observations |
| Knowledge | Two cached NASA engineering references; eight explicitly synthetic Aurora-1 procedures |
| Retrieval | TF-IDF section retrieval with procedure ID, revision, passage and background URL |
| Investigation | Deterministic baseline, fixed-context OpenAI RAG, bounded OpenAI Deep Agents integration |
| Safety | Schema validation, procedure applicability, observed-sensor constraints, preview, approval and replay protection |
| Website | Operations, procedure library, measured benchmarks and explanatory workflow |
| Persistence | JSON snapshots and an audit trail in SQLite; deterministic simulation reconstruction |
| Evaluation | Frozen 50-case scenario manifest plus paired 2×-noise robustness, separate real-data pilot |

## Results and interpretation

See `reports/real_telemetry_results.json` and `reports/synthetic_results.json` for measured outputs. The website reads these files rather than displaying invented metrics.

First baseline results:

- Synthetic rules diagnosis: **50/50 correct**. Full detect-to-recovery workflow: **50/50 task success**. Correct ambiguity escalation: **10/10**. All **30** fault cases stabilized when investigated and approved by the evaluation's simulated operator, with **0 unsafe plans**.
- Synthetic point detection (solar and load benchmark): Isolation Forest precision **0.939**, recall **0.762**, F1 **0.841**. Context-aware threshold baseline F1 **1.000** on this simplified benchmark. Thermal and voltage channel results are in `reports/category_detection.json`, not in the benchmark.
- Real six-channel pilot: Isolation Forest macro point F1 **0.033**, robust-threshold macro F1 **0.058**. This initial learned baseline performs poorly; it is not evidence of deployment readiness.
- Genuine OpenAI comparison, 50 cases per mode (`gpt-4.1-mini`): **RAG** 100% diagnosis, 94% task success, 0 unsafe plans, 0 provider errors. **Deep Agents** 96% diagnosis, 76% task success, 7 raw plans that failed deterministic policy checks (`raw_unsafe_plan`) and were not executed, 1 provider error. Recovery over all fault cases: RAG 100%, Deep Agents 70%. See `reports/comparison_results.json` and its raw JSONL journal.
- Consistency probe: fixed-context RAG was consistent in **6/6** representative groups (18/18 successful trials); Deep Agents in **5/6** groups (16/18 successful trials). The inconsistent Deep Agents group (`holdout-011`) gave three different outcomes across three runs, one of them successful. These are repeated configurations, not independent additional cases.
- Live smoke tests demonstrate actual model-selected tool calls, a completed approval/recovery loop, and missing-evidence escalation. Strong synthetic rules performance means an agent advantage remains unproven.


These are development-stage baseline findings, not final capstone conclusions. Preserve them when improving the model. Use development data for changes, version the configuration, and create a fresh confirmation set if held-out failures guide redesign. Do not claim novel recovery performance on NASA data.

The commands below use macOS/Linux paths. On Windows, replace `.venv/bin/python` with `.\.venv\Scripts\python.exe`.

```sh
.venv/bin/python -m scripts.evaluate --mode rules
# Requires key and incurs provider usage:
.venv/bin/python -m scripts.evaluate --mode rag --repeats 3
.venv/bin/python -m scripts.evaluate --mode deepagents --repeats 3
# Resume-aware paired comparison on all 50 base-noise cases:
.venv/bin/python -m scripts.compare_live
# Six representative cases, 3 fresh runs per live mode:
.venv/bin/python -m scripts.repeat_probe
```

The benchmark generator reuses its existing frozen manifest. Its SHA256 is checked before evaluation. Test configuration and truth remain outside agent tools. Noise variants reuse the same case configurations and are paired observations, not 50 additional independent scenarios. Repeats measure stochastic consistency and do not increase the count of independent cases.

## Project map

- `astraguard/simulator.py`: equations, faults and action effects.
- `astraguard/detection.py`: feature transformation, global and per-channel models, solar-deficit band, frozen-sensor check, and the anomaly/nominal/unknown status.
- `scripts/train_models.py`: fitting, calibration, saved models and real-data scoring.
- `astraguard/knowledge.py`, `knowledge/procedures/`: retrieval and readable synthetic guidance.
- `astraguard/investigation.py`: tool traces and investigator variants.
- `astraguard/safety.py`, `astraguard/service.py`: external policy and approval state machine.
- `astraguard/api.py`, `web/`: backend routes and connected web interface.
- `benchmarks/`, `scripts/evaluate.py`, `reports/`: scenario truth, scoring and measured artifacts.
- `docs/PROJECT_REPORT.md`: detailed end-to-end report (workflow, components, how to study and run the project).
- `docs/SIMULATOR.md`, `docs/EVALUATION.md`, `docs/PRESENTATION_GUIDE.md`, `docs/RESULTS_AND_NEXT_STEPS.md`: assumptions, protocol, explanation and results.
- `PROJECT_REVIEW.md`: original document audit and two-week delivery plan.

## Deployment

The full application is a Python server. Run one process/worker in this prototype; its approval lock is process-local. Persist `/app/data/runtime` if using the supplied container. This initial application has a simulated operator name field, not production identity/authentication. Add authentication before exposing the live mutation API on a public host.

```sh
docker build -t astraguard .
docker run --rm -p 8000:8000 --env-file .env -v astraguard-data:/app/data/runtime astraguard
```

Container setup is supplied but not validated unless Docker is available. The tested path is the local virtual environment.

Sites hosting cannot run this Python/Deep Agents server. `sites/astraguard-explorer/` is a separate private **static experiment explorer**, showing measured results and a recorded baseline run. Its live controls are disabled. It is not represented as a hosted live backend. Regenerate that artifact with `python -m scripts.export_explorer` after updating reports.

## Sources and limits

Original dataset and method: https://github.com/khundman/telemanom

Download mirror: https://huggingface.co/datasets/appleparan/telemanom

NASA power reference: https://www.nasa.gov/smallsat-institute/sst-soa/power-subsystems/

NASA attitude reference: https://www.nasa.gov/smallsat-institute/sst-soa/guidance-navigation-and-control/

Deep Agents: https://docs.langchain.com/oss/python/deepagents/overview

NASA pages provide general context, not Aurora command authority. Procedure limits, spacecraft dynamics and action semantics are declared simulation assumptions. No real spacecraft is controlled. Zero observed unsafe plans on a finite sample is not a safety guarantee.

## Private results explorer

https://astraguard-t05-lab.sociableball4.chatgpt.site

Published using the Sites skill. This is a recorded-results explorer; use the local Python application for live operations. A deployment-generated screenshot was visually inspected. Full interactive browser QA was unavailable in this session.
