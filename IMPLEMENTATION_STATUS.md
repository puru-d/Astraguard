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
- EPS-native golden evaluation adds 500 unique development configurations (400 Rules-only and 100 disjoint paired cases), isolated production-service trials, conservative journal resume, provenance-bound reports and an additive Evaluation dashboard. No Aurora cases/results are inherited.
- Final golden evaluation (November 30, 2026 UTC / December 1 local completion): Rules passed 299/400 in the Rules-only stage; paired Rules 75/100, RAG 20/100 and Deep Agents 23/100. All 700 planned mode trials completed with zero execution errors. Exact coverage/current fingerprints and durable journal results were verified; matched three-mode coverage is 100/100. Human review remains pending.
- Chat-only provider overrides preserve embedding configuration and existing investigation budgets. On November 30, 2026, authenticated QGenie model discovery, a Responses preflight and actual RAG/Deep Agents trials verified `qgenie-api.qualcomm.com/v1` with `azure::gpt-5.4-mini` (reasoning `none`). Credentials remain outside tracked files; embedding configuration is unchanged.
- LangSmith parent/tool/model tracing is optional. Deterministic and OpenAI RAG traces were uploaded and read back during verification; keys and hidden experiment objects are excluded.
- November 30, 2026 integration checks: 193 Python tests and 19 JavaScript control tests passed, including the existing replay controls. The final local API worker completed an offline Rules single case. Original baseline: 49 Python/six JavaScript passes. Detector/core contribution tests separately recorded 117 passes; their original Streamlit UI/demo suite was excluded. HTTP, syntax, DOM-reference and artifact/secret checks passed.

## Boundaries and remaining work

- Interactive browser/responsive visual QA and a Docker image build remain unverified in this environment.
- No hosted live EPS backend was deployed. The separate static explorer remains an earlier Aurora artifact.
- Fault injections, applicability rules, operating limits and response effects are project assumptions. A mitigation/recovery result does not prove physical repair or flight-command effectiveness.
- The first-alert workflow probe retains missed/ambiguous cases. Retrieval's source-passage coverage is weaker than its SOP routing.
- A large unbiased end-to-end agent comparison, repeated-run study under the current semantic retriever, and expert-reviewed retrieval/answer-faithfulness labels have not been completed.
- The golden set is a development evaluation over fourteen shared recording backgrounds; human label/evidence review remains pending. The automated audit checked all 500 references, with 422 having no findings and 78 needing review. Paid RAG/Deep Agents completed the lexical paired comparison; strict semantic/hybrid golden runs remain unevaluated. See [EPS_GOLDEN.md](docs/EPS_GOLDEN.md) for measured results and commands.
- Final course report, slides and current demo recording require preparation/review; the submission checklist is in [PRESENTATION_GUIDE.md](docs/PRESENTATION_GUIDE.md).

## Read next

[README](README.md) → [setup](docs/SETUP.md) → [pipeline walkthrough](docs/PIPELINE_WALKTHROUGH.md) → [evaluation](docs/EVALUATION.md) → [validation](docs/EPS_VALIDATION.md).

Additional references: [retrieval comparison](docs/RETRIEVAL_COMPARISON.md), [LangSmith setup](docs/LANGSMITH.md), [migration](docs/EPS_MIGRATION.md), [source credits](docs/THIRD_PARTY.md). Earlier Aurora notes remain in [LEGACY_IMPLEMENTATION_STATUS.md](docs/LEGACY_IMPLEMENTATION_STATUS.md).
