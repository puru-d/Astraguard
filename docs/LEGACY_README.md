# AstraGuard AI

A working local spacecraft anomaly-response lab with trained anomaly detectors, actual procedure retrieval, explicit operator approval, simulator recovery, persistent traces and reproducible baseline experiments.

**Current status:** the deterministic baseline completes the full loop. OpenAI fixed-context RAG and a bounded Deep Agents investigator have been exercised using the configured local key. The first 50-case comparison is complete. Both diagnose these synthetic cases correctly, but the agent currently underperforms the simpler baseline on valid end-to-end response.

## Start here

This is the historical Aurora guide. The current EPS setup is in the root README. Old presentation recordings and submission archives have been removed from the current checkout and remain in Git history. Git LFS is not required for the current application files:

```sh
git clone https://github.com/puru-d/Astraguard.git
cd Astraguard
```

Then follow **Fresh setup** below, copy `.env.example` to `.env`, and add your own API key locally. The repository excludes `.env`, the virtual environment, runtime databases, caches, and nested Git metadata. Downloaded telemetry, saved models and experiment results are included.

The project virtual environment and trained artifacts already exist on this Mac:

```sh
sh scripts/run_local.sh
```

Open **http://127.0.0.1:8000**. API documentation is at **http://127.0.0.1:8000/docs**.

Choose a scenario, click **Run scenario**, then **Investigate incident**. Review the retrieved procedure sections, policy results and recovery preview. Enter an operator name, then approve or reject. Approval executes only that plan and verifies sustained power stabilization from actual resulting telemetry.

Use **Ambiguous / missing evidence** to demonstrate escalation, or **Normal eclipse** to demonstrate monitoring without commanding a recovery.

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

## Fresh setup

Python 3.11 or newer is required. This Mac's default `python3` is 3.8; use `/usr/local/opt/python@3.13/bin/python3.13` to create the environment.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
.venv/bin/python -m scripts.download_data
.venv/bin/python -m scripts.build_corpus
.venv/bin/python -m scripts.train_models
.venv/bin/python -m scripts.build_benchmark
.venv/bin/python -m scripts.evaluate --mode rules
.venv/bin/python -m pytest -q
sh scripts/run_local.sh
```

`requirements.lock.txt` records tested dependency versions; `pyproject.toml` describes direct dependencies. A prebuilt cryptography 45.0.7 wheel was used to avoid a native compilation failure on this Mac.

## What has actually been built

| Component | Implementation |
| --- | --- |
| Real telemetry | Six preselected SMAP/MSL Telemanom channels, official labels, mirrored arrays, hashes and provenance |
| Public-data models | Per-channel Isolation Forests with causal features and separate normal-training validation thresholds |
| Aurora model | Separate nominal-state Isolation Forest; saved artifact, model card and feature schema |
| Simulator | 1 Hz seeded energy balance, three faults, eclipse and missing-evidence context, noisy sensor observations |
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

- Synthetic rules diagnosis: **50/50 correct**. Full detect-to-recovery workflow: **45/50**, because the learned detector missed some cases. Correct ambiguity escalation: **10/10**. All 30 fault cases stabilized when investigated and approved by the evaluation's simulated operator.
- Synthetic point detection: Isolation Forest precision **0.972**, recall **0.683**, F1 **0.802**. Context-aware threshold baseline F1 **1.000** on this simplified benchmark.
- Real six-channel pilot: Isolation Forest macro point F1 **0.033**, robust-threshold macro F1 **0.058**. This initial learned baseline performs poorly; it is not evidence of deployment readiness.
- Genuine OpenAI comparison, 50 cases per mode: **RAG 100% diagnosis / 90% task success; Deep Agents 100% diagnosis / 76% task success**. There were zero provider errors. Six Deep Agents proposals failed deterministic policy checks and were blocked. See `reports/comparison_results.json` and its raw JSONL journal.
- Consistency probe: fixed-context RAG was consistent in **6/6** representative groups (18/18 successful trials); Deep Agents in **4/6** groups (15/18 successful trials). These are repeated configurations, not independent additional cases.
- Live smoke tests demonstrate actual model-selected tool calls, a completed approval/recovery loop, and missing-evidence escalation. Strong synthetic rules performance means an agent advantage remains unproven.

These are development-stage baseline findings, not final capstone conclusions. Preserve them when improving the model. Use development data for changes, version the configuration, and create a fresh confirmation set if held-out failures guide redesign. Do not claim novel recovery performance on NASA data.

## Reproduce comparisons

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
- `astraguard/detection.py`: feature transformation and inference.
- `scripts/train_models.py`: fitting, calibration, saved models and real-data scoring.
- `astraguard/knowledge.py`, `knowledge/procedures/`: retrieval and readable synthetic guidance.
- `astraguard/investigation.py`: tool traces and investigator variants.
- `astraguard/safety.py`, `astraguard/service.py`: external policy and approval state machine.
- `astraguard/api.py`, `web/`: backend routes and connected web interface.
- `benchmarks/`, `scripts/evaluate.py`, `reports/`: scenario truth, scoring and measured artifacts.
- `docs/SIMULATOR.md`, `docs/EVALUATION.md`, `docs/PRESENTATION_GUIDE.md`: assumptions, protocol and explanation.
- Original planning reviews and midterm documents: available in Git history, removed from the current checkout.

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
