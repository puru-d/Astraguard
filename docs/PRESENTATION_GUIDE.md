# Presenting the current AstraGuard EPS project

This guide describes the current BIRDS EPS application and semantic retrieval. The earlier Aurora presentation guide is retained in [LEGACY_PRESENTATION_GUIDE.md](LEGACY_PRESENTATION_GUIDE.md).

## Course requirements

The course presentation guidelines specify **ten minutes for presentation and demo, followed by five minutes of Q&A**. All team members must attend and be ready to answer questions about their work. Final submission is due **3 December 2026**: report, slides, demo recording and source code; a deployment link is optional. Keep a backup recording. There is no mandatory report/slide template. The original course handouts are kept outside this cleaned repository.

The four equally weighted categories are presentation/communication, scope/impact, AI/ML technical depth/evaluation, and system engineering/deployment. The project should demonstrate measured work in each category rather than substitute architecture labels for evidence.

## Suggested ten-minute structure

| Time | Content |
|---|---|
| 0:00–1:00 | Operator problem and scope: similar EPS symptoms can imply different faults or normal orbital context |
| 1:00–2:00 | Public BIRDS measurements, held-out recording split, controlled fault injection and what remains synthetic |
| 2:00–3:20 | ML virtual sensors, 43 features, engineering-rule comparator and reproduced batch results |
| 3:20–4:20 | Query construction, source chunks, three retrieval methods and the measured semantic selection |
| 4:20–7:10 | Live local demo: recorded telemetry → evidence → cited plan → approval → mitigation, plus a short missing-evidence example |
| 7:10–8:10 | One LangSmith trace: model call, query, retrieved chunk and independent validation |
| 8:10–9:20 | Distinguish detector, first-alert workflow, retrieval and live smoke metrics; show at least one retained failure |
| 9:20–10:00 | Contributions, useful impact, limitations and next experiment |

Prepare slides to this schedule; avoid reading every feature or showing lengthy raw traces. Keep a local backup recording ready so an API or network delay does not consume the presentation slot.

## Opening explanation

“We built an operator-reviewed investigation lab for CubeSat electrical-power telemetry. We replay public BIRDS recordings and insert controlled faults into held-out captures. A hybrid detector combines learned channel relationships with engineering rules. An investigator uses observed evidence and retrieved guidance to propose a response or escalate. Independent checks and a human decision control every simulated action. We preserve separate evaluations for detection, retrieval and workflow behavior.”

This wording distinguishes real recordings from injected failures and simulated responses. The relevant confusable mechanisms include power-generation faults, battery/power-path faults and measurement faults; thermal scenarios extend coverage. Ordinary eclipse and missing data are explicit context/abstention cases.

## Rehearse the demo

1. Start the server beforehand and check `/api/health`. Confirm the intended model, retrieval mode and optional tracing configuration. A cloud trace from an earlier session does not prove the current server is configured.
2. Open Operations. Choose **Dead solar panel**, **TSURU_2021-04-20**, seed **42**. Start replay and pause promptly if explaining the exact initial thirty-minute snapshot.
3. Show a panel-voltage chart and a few real measurements. Explain that playback uses recorded sample time: at 1×, one sample interval per update; 2× through 20× receive more intervals while preserving every sample. Fault modifications are deliberate experiment inputs. See [fixed-input alert timings](DEMO_TIMINGS.md).
4. Point to the latest ML score and the rule evidence separately. The ML number measures unusual relationships; a rule supplies a specific candidate. Do not call the score a failure probability.
5. Investigate with deterministic mode first for a reliable complete local example. Show a supporting observation, the actual `search_procedures` query and a cited chunk. Explain the team SOP versus NASA-reference distinction.
6. Inspect policy and preview, enter the operator name and approve. Panel derating leaves failed-panel readings unchanged; report **mitigated**, not repaired.
7. Show a prepared **Missing evidence** case: unknown, no action and escalation. If using a live OpenAI investigation, allow for variable latency and possible valid escalation. Do not force a command to make the demo look successful.
8. If time permits, show a LangSmith RAG/agent trace and one retrieval comparison query. The Knowledge library selector affects that search only, not the investigation's configured default.

Battery-undervoltage recovery is an optional alternate demo, requiring replay to reach a confirmed alert. Its recovery is an idealized decay toward the clean source recording. Prepare the specific state in advance rather than wait through a long capture during the ten-minute slot.

## Numbers to explain correctly

| Number | Meaning |
|---|---|
| 18 channels / 43 features | Current measurements plus derived history/context quantities |
| 20 train / 14 held-out recordings | Recording sheets; not twenty/fourteen independently held-out spacecraft |
| 94.0% recall, 99.7% event precision, 2.4% benign-run alarms | Injected batch detector benchmark, rules + ML hybrid |
| 16/19 fault recall, 17/25 first-alert diagnosis | Small chronological workflow probe, including retained early/generic failures |
| Semantic 32/35 versus lexical 24/35 hit@6 | Held-out query wording in a team-authored retrieval benchmark; not answer accuracy |
| 70 Python / 18 JavaScript tests | Software behavior checks; not statistical evidence of spacecraft safety |

The original eleven retrieval probes were wiring checks. The 52-query comparison adds paraphrases and source-passage targets, but judgments remain incomplete. Only two of four held-out reference-passage questions were hits for semantic retrieval. Keeping this limitation visible strengthens the evaluation's credibility.

## Q&A connections

| Question | Answer / code to inspect |
|---|---|
| Where is the ML? | Eighteen saved gradient-boosted virtual sensors in `eps_guard_v/src/eps_guard/ml.py`; training in `scripts/prepare_eps.py` |
| Why 43 features? | Eighteen instantaneous readings plus 25 historical/context/engineering quantities; see [walkthrough](PIPELINE_WALKTHROUGH.md) |
| How does an ML score become a search? | Persistent scores become generic events; rules and observed checks produce an incident, and `_rag_query()` builds descriptive text. A numeric score does not directly map to a fault name |
| Does the investigator know the dropdown answer? | It receives observations and detected candidates, not hidden scenario labels, random seed or clean counterfactual |
| Why use rules with ML? | The measured hybrid is stronger than the standalone models on this benchmark; rules also provide interpretable fault candidates |
| What makes Deep Agents agentic? | It chooses evidence, trend, retrieval and preview tool calls; fixed-context RAG receives a predetermined context |
| Did you prove an agent advantage? | No. The current live checks establish integration; an unbiased matched-input comparison and repeated trials are still needed |
| Do you use a vector database? | A local normalized embedding matrix and exact cosine search; query vectors are cached in SQLite. No separate vector-service deployment is required |
| Why choose semantic rather than BM25 + embeddings? | It won the predeclared development objective; all three methods and held-out wording results remain available |
| Are procedures NASA-authorized commands? | No. NASA material is engineering context; experiment actions are defined by team-authored SOPs and explicit policy |
| How are wrong actions prevented? | Schema, actual retrieved IDs, observed target/diagnosis checks, read-only preview, explicit version-bound approval and execution-time validation |
| Can recorded data prove command recovery? | No. The experiment defines intervention/response effects; original real recordings allow advisory output only |
| What is deployed? | The EPS website runs on a local FastAPI server. The existing hosted static site is an earlier recorded Aurora explorer; Docker configuration is supplied but its build is unverified |
| What does LangSmith add? | Inspectable model/tool/retrieval traces, separate from the SQLite operator audit; it is optional and not an action authority |

## Final submission checklist

The team is preparing the final report and slides outside the repository and will add them when ready. Final presentation files, the separate learning guide and the demo recording are currently excluded from this checkout. Use [the existing pipeline walkthrough](PIPELINE_WALKTHROUGH.md) to rehearse code connections:

- [ ] Add the team's final report describing current EPS implementation, source attribution, assumptions, experiments, failures and contribution credit.
- [ ] Add the team's final slides, with timing rehearsed and metric definitions matching the report.
- [ ] Current working-application demo recording and a playable local backup.
- [ ] Source-code repository/commit shared with colleagues, tested from a fresh environment, without credentials.
- [ ] All members rehearse their actual contributions and the basic data → features → score → evidence → query → plan connection.
- [ ] Optional deployment link, clearly labeled if it shows only recorded artifacts.

The timing, submission date and rubric above were transcribed from the course presentation guidelines before repository cleanup. The original handouts, professor feedback, planning review and midterm assets have been removed from this checkout; they remain available in Git history. See [the submission review](SUBMISSION_REVIEW.md) for the implemented evidence and remaining handoff work.

## Human-in-the-loop demonstration

For an actionable plan, show the cited SOP, independent validation, operator name and Approve/Reject controls. For monitoring or escalation, show the named source in **Why this recommendation?**, expand the exact passage, and enter a reviewer name to **Acknowledge report**. Explain that acknowledgement records review and executes nothing. Playback resumes only when explicitly requested after review. Never describe a model interpretation as a verbatim source instruction. See [the implementation and live-smoke limits](HUMAN_REVIEW.md).
