# AstraGuard EPS Investigation Lab

AstraGuard replays public BIRDS CubeSat electrical-power recordings, detects abnormal behavior with engineering rules and learned virtual sensors, retrieves source-backed guidance, and produces an operator-reviewed response plan. It includes a local website, saved models, reproducible evaluations, and optional LangSmith tracing.

**Current application:** BIRDS EPS v2 with semantic retrieval v3. **All responses are controlled simulations.** Original recordings support advisory investigation only. The earlier Aurora simulator, NASA SMAP/MSL pilot and their results are preserved as [legacy experiments](docs/LEGACY_README.md).

For the final evidence-to-requirements mapping, remaining deliverables and offline reviewer commands, see [submission review](docs/SUBMISSION_REVIEW.md). A quick check after setup is `.venv/bin/python -m scripts.check_submission`; it uses no API credits and does not run the benchmark.

## Start from a fresh clone

Python **3.13** is the verified runtime; the system's default `python3` may be older. The commands below target macOS/Linux. The current application files do not require Git LFS; install it if large recordings or archives are added later.

```bash
git clone https://github.com/puru-d/Astraguard.git
cd Astraguard
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
cp .env.example .env
sh scripts/run_local.sh
```

Open **http://127.0.0.1:8000**. Saved models, BIRDS workbooks/processed inputs, cached NASA references and the embedding index are included; training and document downloads are not required to start the app.

For an existing checkout, keep your `.env` and add missing fields from `.env.example` instead of copying over it. Restart the server after code or environment changes. Refresh the browser to load updated assets. On Windows, use `.venv\Scripts\python.exe` in place of `.venv/bin/python`, and launch with `-m uvicorn astraguard.api:app --host 127.0.0.1 --port 8000` instead of the shell script.

## Configure the services

| Capability | Required configuration |
|---|---|
| Replay, detector, deterministic investigation and approval | No external service required |
| Semantic retrieval for a previously unseen query | `OPENAI_API_KEY`; falls back to explicitly labeled lexical retrieval when unavailable |
| OpenAI RAG / Deep Agents investigation | `OPENAI_API_KEY`; `OPENAI_MODEL` defaults to `gpt-4.1-mini` |
| Optional LangSmith tracing | LangSmith key, tracing flag and destination; see [setup](docs/LANGSMITH.md) |
| Choose a retrieval method manually | `EPS_RETRIEVAL_MODE=lexical`, `semantic`, or `hybrid`; blank uses the evaluated default |

Set credentials only in `.env` on the server. Each teammate should supply their own credentials. Keys, virtual environments, query caches, runtime databases and copied Git metadata are excluded from Git. `.env.example` contains placeholders only. Novel embedding queries and live OpenAI investigations incur provider usage; replay itself does not call an LLM.

## Try the application

1. Select **Dead solar panel**, **TSURU_2021-04-20**, seed **42**, then **Start replay**. The initial received window is thirty recorded minutes. This recording is a worksheet in `TSURU.xlsx`.
2. Telemetry advances automatically. Choose **1× / 2× / 3× / 5× / 10× / 20×** beside Pause/Resume to receive the selected multiple of source sample intervals per update. For a 10-second recording this means 10 through 200 recorded seconds per update; 1× is the original replay rate, not real-time playback. Every received sample still enters detection. The chart scrolls over the latest twenty recorded minutes. Use **Pause replay / Resume replay** to inspect it.
3. Click **Investigate incident**. Playback pauses first. Choose the deterministic baseline, OpenAI RAG, or OpenAI Deep Agents, and inspect the actual tool trace and retrieved chunks.
4. If a valid response awaits approval, enter an operator name and approve or reject it. The panel-derating example acknowledges reduced capacity; its failed measurements stay failed. No physical repair is claimed.
5. Try **Battery undervoltage** and let replay reach a confirmed alert for an idealized recovery example. Try **Missing evidence** for abstention. Use **Original recording → RAAVANA_2021-02-13** for advisory analysis of recorded fault evidence.

All three investigation modes use the same operator-approval gate: a supported action must pass independent checks before approval controls appear. Monitoring, escalated and blocked reports instead require a named **Acknowledge report** step. This records review without authorizing or executing an action. A pending approval freezes playback, including at 20×. After acknowledging a monitoring/escalation/blocked report, explicitly resuming receives new evidence and clears that report; a new investigation is required. Loading a saved incident is paused. Playback also pauses when the tab is hidden or a request fails, and stops at the recording end.

New responses include **Why this recommendation?**, with the retrieved SOP title, chunk ID, the investigator's explanation, and the exact passage. See [human review and source attribution](docs/HUMAN_REVIEW.md). The v2.1 prompt clarifies controlled-experiment versus original-recording authority; it does not force an action when evidence is uncertain.

For presentation rehearsal, use the [fixed-input alert timing guide](docs/DEMO_TIMINGS.md). Its times apply to the exact recording and seed shown, start from the initial 30-minute window, and distinguish faults, generic residual alerts, missing evidence and a benign-case false alarm. At high speed, the visible alert can appear on a later update boundary.

The **Knowledge library** lets you compare three retrieval methods for the same text query. That selector changes library searches only; investigations use the configured default. **Evaluation** displays model/retrieval comparisons and recorded smoke results.

**Golden Set & Report** is a separate read-only tab for the colleague's saved 385-case evaluation. It shows the recorded comparison, case definitions, offline HTML report and downloadable evidence. It has no benchmark execution controls and makes no model calls. The submitted [evaluation source and instructions](evaluation/README.md) include an isolated reference runner; the saved reference code is isolated from the live investigator and its human-review flow. The saved results use lexical retrieval, a v3 reference investigator and mixed-model retries; human label review is pending. They are not fresh scores of the live semantic-retrieval configuration.

## How the pipeline connects

```text
BIRDS recording + optional controlled fault injection
  → received prefix → cleaning and illumination context
  → 43 features → rules + virtual-sensor ML → incident evidence
  → text retrieval query → cited chunks → investigator plan
  → independent policy and response preview → operator decision
  → simulated response → post-response detector verification
```

- **Measurements:** 18 channels—voltage/current/temperature for five panels and the battery. Panel voltage units are normalized to volts; battery current is negative when charging. State of charge, payload demand, attitude and array-deployment position are not fabricated.
- **Features:** 18 current measurements plus 25 history/context/engineering quantities. Rolling peaks, ratios and averages use received history. The operational battery-load estimate uses earlier eclipse readings only.
- **ML:** eighteen gradient-boosted virtual sensors predict channels from features excluding their own measured target. Persistent standardized prediction residuals provide an anomaly score and channel attribution. The score is not a probability or a fault diagnosis.
- **Rules:** contextual patterns provide specific fault candidates. Unexplained ML events supplement them. A rule can confirm an anomaly even when the latest ML score is below threshold.
- **Retrieval:** the incident's candidate fault, observed checks and component vocabulary form a search query. Semantic retrieval embeds that query and searches a normalized local vector matrix. The dropdown's hidden injected fault label is not passed to the investigator.
- **Investigation:** deterministic mode uses explicit code; RAG receives fixed observed context; Deep Agents chooses bounded evidence/retrieval/preview tools. It has no execution, shell, file-access or delegated-subagent tools.
- **Policy:** cited SOPs/chunks must have been retrieved; action and target must match measured event evidence. Original recordings cannot execute responses. Plans are bound to incident/plan versions; stale or repeated approval is rejected.

For a numerical, file-by-file example, read [the pipeline walkthrough](docs/PIPELINE_WALKTHROUGH.md).

## Retrieval and knowledge

The corpus contains **19 documents and 2,138 chunks**, including 661 pages from two NASA PDFs, engineering notes and fourteen team-authored experiment SOPs. Every PDF chunk retains source and file-page information. NASA documents are engineering references; the Fault Management Handbook is an unapproved draft. They are not BIRDS flight-command procedures.

| Retrieval method | Held-out wording queries with a judged-relevant result in the top six |
|---|---:|
| Preserved BM25 + TF-IDF | 24/35 (68.6%) |
| **Semantic embeddings — current default** | **32/35 (91.4%)** |
| BM25 + embeddings | 30/35 (85.7%) |

The default was selected using a separate 17-query development split. These are small, team-authored and incomplete relevance judgments. They do not establish answer faithfulness; source-passage retrieval remains weaker than procedure routing. All three methods retain exact SOP lookup, abstention routing and source-diversity controls. See [the retrieval comparison](docs/RETRIEVAL_COMPARISON.md).

The dense index uses OpenAI `text-embedding-3-small`, 1,536 dimensions, and exact cosine search over a local NumPy matrix. Query embeddings are cached in ignored SQLite storage. No separate vector database service is required. If embedding retrieval fails, the returned chunks clearly identify the lexical fallback.

## Results and their boundaries

| Experiment | Recorded result | What it measures |
|---|---|---|
| BIRDS batch detector benchmark | Hybrid recall **94.0%**, event precision **99.7%**, benign-run alarm rate **2.4%** | Synthetic faults injected into fourteen held-out real recording sheets; 266 fault and 42 benign runs |
| Chronological workflow probes | Correct-type fault recall **16/19**; first-alert diagnosis **17/25** | Two-recording integration set; one of 26 requested injections did not fit; early generic alerts may escalate |
| Retrieval comparison | Semantic test hit@6 **32/35** | Held-out query wording against the same corpus; not new spacecraft failures |
| Latest semantic integration smoke | Three valid final plans; deterministic panel mitigation; RAG panel diagnosis with escalation; Deep Agents abstention | Wiring and policy checks, not a comparative agent-success benchmark |

Twenty clean recordings train the EPS model, and fourteen disjoint recordings provide test backgrounds. The split is by recording sheet, not by entire workbook or unseen satellite. Repeated injections share source recordings. The original saved hybrid result reproduced, and retraining with a past-only load feature retained its batch metrics. ML alone is weaker than the hybrid; **94% is not an ML-only or end-to-end agent result**.

All command effects are experiment assumptions. Some injected disturbances decay toward a hidden clean recording after an approved response; this is not a validated physical dynamics model. Hardware panel failures are acknowledged as mitigated without restoring readings. Recovery checks recent events and ML flags over the final 180 seconds. No real spacecraft commands are sent, and zero observed policy violations is not a safety guarantee.

See [evaluation definitions](docs/EVALUATION.md), [verification evidence](docs/EPS_VALIDATION.md), and [current status / remaining work](docs/SUBMISSION_REVIEW.md).

## Reproduce or extend

Rebuilding is optional for a normal clone. These commands retain the supplied experiment artifacts and write new model outputs under `models/eps_v2/`:

```bash
.venv/bin/python -m scripts.prepare_eps
.venv/bin/python -m scripts.build_eps_corpus
.venv/bin/python -m scripts.build_embeddings --queries benchmarks/retrieval_v3.json
.venv/bin/python -m scripts.evaluate_retrieval --select-default
.venv/bin/python -m scripts.evaluate_eps
.venv/bin/python -m pytest tests -q
node --test tests/replay_controls.test.cjs
```

The optional JavaScript checks require Node. Python tests force offline defaults even if your `.env` enables tracing or semantic services. `--queries` pre-populates the local evaluation-query cache; strict retrieval evaluation never disguises a fallback as a semantic result. Rebuilding the corpus invalidates its old embedding index and frozen benchmark fingerprint; changes require a new versioned evaluation, not edited test labels.

For six genuine OpenAI smoke trials with a simulated evaluation operator:

```bash
.venv/bin/python -m scripts.evaluate_eps --live-only
```

This uses API credits and overwrites `reports/eps_live_trials.json`; archive earlier live-trial files first. If code, prompts or retrieval change, do not present previous live results as a fresh evaluation of the new version.

## Documentation and repository map

Final submission files are included: [project report](T05_AstraGuard_Project_Report.pdf), [presentation](T05_AstraGuard_Presentation.pptx), and [demo recording](T05_AstraGuard_Demo_Recording.mp4). The application, supporting technical documentation and saved evaluation evidence remain included. For learning the pipeline, start with the [code walkthrough](docs/PIPELINE_WALKTHROUGH.md). The separate Word learning guide is not included in this checkout.

| Guide / area | Contents |
|---|---|
| [Setup and troubleshooting](docs/SETUP.md) | Fresh/existing checkout, credentials, fallback, operating systems, Docker and common failures |
| [Pipeline walkthrough](docs/PIPELINE_WALKTHROUGH.md) | One recorded dead-panel example, features, model outputs, query construction and approval |
| [Evaluation](docs/EVALUATION.md) | Separate detector, workflow, retrieval and agent protocols and denominators |
| [Golden set and saved report](evaluation/README.md) | Read-only presentation, frozen evidence, isolated reference source and separate execution commands |
| [Presentation guide](docs/PRESENTATION_GUIDE.md) | Ten-minute presentation/demo outline, Q&A and submission checklist |
| [LangSmith](docs/LANGSMITH.md) | Optional cloud tracing, safe payload boundaries and verification |
| [Retrieval comparison](docs/RETRIEVAL_COMPARISON.md) | Lexical/semantic/hybrid results, index provenance and limitations |
| [EPS migration](docs/EPS_MIGRATION.md) | Contributed detector integration and preserved legacy behavior |
| `astraguard/eps_*.py`, `embeddings.py`, `observability.py` | Primary backend, retrieval, safety and tracing |
| `eps_guard_v/` | Contributed EPS code, public workbooks and required processed artifacts |
| `knowledge/eps/`, `models/eps_v2/`, `benchmarks/`, `reports/` | Cached corpus/index, saved detectors, frozen manifests and experiment evidence |
| `web/`, `astraguard/api.py` | Current website and API |
| `web/legacy/`, `astraguard/legacy_api.py`, `sites/astraguard-explorer/` | Earlier Aurora UI/API and recorded static explorer |

The local Python website is the working EPS application. The separately hosted static explorer remains an earlier recorded Aurora artifact; it is not a hosted EPS backend. Docker configuration is supplied, but an image build has not been verified because the local Docker daemon was unavailable.

Credit: the EPS detector, BIRDS preprocessing, fault catalogue, injection benchmark and original results were supplied through the colleague's **EPS Guard** project. AstraGuard adds causal replay, OpenAI investigation, retrieval comparisons, approval enforcement, observability and integration evaluation. Public data: [BIRDS EPS dataset](https://github.com/BIRDSOpenSource/EPS_dataset). See [source and contribution notes](docs/THIRD_PARTY.md).
