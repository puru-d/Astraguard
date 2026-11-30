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
- LangSmith parent/tool/model tracing is optional. Deterministic and OpenAI RAG traces were uploaded and read back during verification; keys and hidden experiment objects are excluded.
- Recorded checks: 49 Python tests and six JavaScript replay-control tests passed. Detector/core contribution tests separately recorded 117 passes; their original Streamlit UI/demo suite was excluded. HTTP, syntax, DOM-reference and artifact/secret checks passed.

## Boundaries and remaining work

- Interactive browser/responsive visual QA and a Docker image build remain unverified in this environment.
- No hosted live EPS backend was deployed. The separate static explorer remains an earlier Aurora artifact.
- Fault injections, applicability rules, operating limits and response effects are project assumptions. A mitigation/recovery result does not prove physical repair or flight-command effectiveness.
- The first-alert workflow probe retains missed/ambiguous cases. Retrieval's source-passage coverage is weaker than its SOP routing.
- A large unbiased end-to-end agent comparison, repeated-run study under the current semantic retriever, and expert-reviewed retrieval/answer-faithfulness labels have not been completed.
- Final course report, slides and current demo recording require preparation/review; the submission checklist is in [PRESENTATION_GUIDE.md](docs/PRESENTATION_GUIDE.md).

## Read next

[README](README.md) → [setup](docs/SETUP.md) → [pipeline walkthrough](docs/PIPELINE_WALKTHROUGH.md) → [evaluation](docs/EVALUATION.md) → [validation](docs/EPS_VALIDATION.md).

Additional references: [retrieval comparison](docs/RETRIEVAL_COMPARISON.md), [LangSmith setup](docs/LANGSMITH.md), [migration](docs/EPS_MIGRATION.md), [source credits](docs/THIRD_PARTY.md). Earlier Aurora notes remain in [LEGACY_IMPLEMENTATION_STATUS.md](docs/LEGACY_IMPLEMENTATION_STATUS.md).
