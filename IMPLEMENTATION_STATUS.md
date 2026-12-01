# Current implementation status

The current application is **BIRDS EPS v2 with retrieval v3**. The supported user experience is the local Python/FastAPI website.

## Implemented and verified

- Public BIRDS workbook/processed inputs and saved models are included for a normal clone.
- Prefix-only cleaning, eighteen measured channels and 43 current/history/context features feed engineering rules and eighteen learned virtual sensors.
- The supplied hybrid results reproduced; retraining with the past-only load feature retained the recorded batch metrics.
- Continuous recorded playback, a scrolling chart, Pause/Resume, request serialization, investigation/approval freezing and stale-plan protection are implemented.
- Deterministic, OpenAI RAG and bounded Deep Agents modes use observed evidence, citable retrieval and independent policy checks. Approval and simulated outcomes are audited locally.
- Semantic retrieval, preserved BM25 + TF-IDF, and BM25 + embeddings are implemented. The 52-query development comparison selected semantic as default; all methods and misses remain inspectable.
- A checksum-bound local embedding index and query cache avoid a separate vector database service. Runtime fallback identifies the method actually used.
- EPS-native golden evaluation uses 385 self-contained v2 configurations (308 Rules-only and 77 disjoint paired cases), excluding 115 expected-unknown references while preserving retained IDs and labels. Archived suite support, manifests and execution/status reports are removed. Unexpected unknown model answers still fail. No Aurora cases/results are inherited.
- Evaluation, Test Dashboard and View Test share one EPS Golden Suite with 385 cases. Full-suite execution schedules 1,155 trials across Rules, RAG and Deep Agents; selected-mode and single-case controls remain available. Combined and per-mode JSON checkpoints, standalone HTML exports, exact case/mode inspection, paid authorization, conservative resume and interrupted-run recovery are implemented. Actions and Target remain visible.
- December 1 combined execution and error resolution: all 1,155 first-pass attempts completed; 434 nano rate-limit failures were retried separately with mini. The 721 previously completed cases were skipped. Latest selected passes are Rules 337/385, RAG 263/385 and Deep Agents 127/385, with 428 failed reference checks and zero unresolved execution errors. All 1,589 actual attempts remain journaled; original errors and per-attempt model provenance are preserved. This is not a fresh same-model benchmark. [Submission overview](reports/eps_golden_submission_overview_v2.html) and [retry acceptance](reports/eps_golden_retry_acceptance_v2.json) provide the verified evidence.
- Latest software verification: 255 Python tests and 33 JavaScript tests passed, including bounded process execution and error-only retry accounting. Saved HTML/JSON, original-report preservation, per-row rescoring and credential exclusion were audited. Human label review remains pending.
- Earlier December 1, 2026 staged evaluation: all 539 trials completed with zero execution errors. Rules-only passed 269/308; paired Rules 68/77, RAG 13/77 and Deep Agents 2/77. All 352 passes and 187 failed reference checks are retained. All rows match the journal and reproduce their saved scores; matched coverage is 77/77. [Earlier HTML results](reports/eps_golden_results_v2.html) and [acceptance audit](reports/eps_golden_acceptance_v2.json) record that execution's verified outputs.
- Chat-only provider overrides preserve embedding configuration and existing investigation budgets. On November 30, 2026, authenticated QGenie model discovery, a Responses preflight and actual RAG/Deep Agents trials verified `qgenie-api.qualcomm.com/v1` with `azure::gpt-5.4-mini` (reasoning `none`). Credentials remain outside tracked files; embedding configuration is unchanged.
- LangSmith parent/tool/model tracing is optional. Deterministic and OpenAI RAG traces were uploaded and read back during verification; keys and hidden experiment objects are excluded.
- December 1, 2026 verification: 219 Astraguard Python tests, 117 detector-core tests and 30 JavaScript tests passed. The separate legacy Streamlit app/demo was excluded; detector-core tests emitted three deprecation warnings. All 385 measured prefixes and seven deterministic active artifact rebuilds were checked. JSON downloads preserve original bytes; HTML exports contain every planned case, Actions and Target. Per-test results and source fingerprints are saved in [the regression report](reports/eps_golden_regression_v2.json).

## Boundaries and remaining work

- Interactive browser/responsive visual QA and a Docker image build remain unverified in this environment.
- No hosted live EPS backend was deployed. The separate static explorer remains an earlier Aurora artifact.
- Fault injections, applicability rules, operating limits and response effects are project assumptions. A mitigation/recovery result does not prove physical repair or flight-command effectiveness.
- The first-alert workflow probe retains missed/ambiguous cases. Retrieval's source-passage coverage is weaker than its SOP routing.
- A large unbiased end-to-end agent comparison, repeated-run study under the current semantic retriever, and expert-reviewed retrieval/answer-faithfulness labels have not been completed.
- The golden set is a development evaluation over fourteen shared recording backgrounds; human label/evidence review and 78 panel target-evidence questions remain pending. Strict semantic/hybrid golden comparisons remain unevaluated. See [EPS_GOLDEN.md](docs/EPS_GOLDEN.md) for the active evaluation, saved-result workflow and commands.
- Final course report, slides and current demo recording require preparation/review; the submission checklist is in [PRESENTATION_GUIDE.md](docs/PRESENTATION_GUIDE.md).

## Read next

[README](README.md) → [setup](docs/SETUP.md) → [pipeline walkthrough](docs/PIPELINE_WALKTHROUGH.md) → [evaluation](docs/EVALUATION.md) → [validation](docs/EPS_VALIDATION.md).

Additional references: [retrieval comparison](docs/RETRIEVAL_COMPARISON.md), [LangSmith setup](docs/LANGSMITH.md), [migration](docs/EPS_MIGRATION.md), [source credits](docs/THIRD_PARTY.md). Earlier Aurora notes remain in [LEGACY_IMPLEMENTATION_STATUS.md](docs/LEGACY_IMPLEMENTATION_STATUS.md).
