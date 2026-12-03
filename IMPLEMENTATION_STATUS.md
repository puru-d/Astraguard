# Current implementation status

The current application is **BIRDS EPS v2 with retrieval v3**. The supported user experience is the local Python/FastAPI website.

## Implemented and verified

- Public BIRDS workbook/processed inputs and saved models are included for a normal clone.
- Prefix-only cleaning, eighteen measured channels and 43 current/history/context features feed engineering rules and eighteen learned virtual sensors.
- The supplied hybrid results reproduced; retraining with the past-only load feature retained the recorded batch metrics.
- Continuous recorded playback with 1×/2×/3×/5×/10×/20× sample delivery, a scrolling chart, Pause/Resume, request serialization, investigation/approval freezing and stale-plan protection are implemented.
- Deterministic, OpenAI RAG and bounded Deep Agents modes use observed evidence, citable retrieval and independent policy checks. Approval and simulated outcomes are audited locally.
- Semantic retrieval, preserved BM25 + TF-IDF, and BM25 + embeddings are implemented. The 52-query development comparison selected semantic as default; all methods and misses remain inspectable.
- A checksum-bound local embedding index and query cache avoid a separate vector database service. Runtime fallback identifies the method actually used.
- LangSmith parent/tool/model tracing is optional. Deterministic and OpenAI RAG traces were uploaded and read back during verification; keys and hidden experiment objects are excluded.
- A separate read-only Golden Set & Report tab presents preserved colleague-generated results and case definitions. The submitted isolated reference evaluator has its own entry point and output directory; the live investigator remains separate from that reference package. Saved scores were rechecked offline, not rerun as fresh model experiments.
- Recorded checks: 69 Python tests and eighteen JavaScript behavior tests passed. Detector/core contribution tests separately recorded 117 passes; their original Streamlit UI/demo suite was excluded. HTTP, syntax, DOM-reference and artifact/secret checks passed.

- Live prompt/policy v2.1 adds explicit experiment authority and source-linked recommendation explanations. Monitoring/escalation/blocked reports require named acknowledgement before resuming; acknowledgement cannot execute an action. Three bounded live smoke checks are preserved separately.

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
