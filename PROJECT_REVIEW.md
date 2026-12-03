# AstraGuard AI: project review and two-week delivery plan

> **Historical planning document (12 November 2026).** The implementation and deadline statements below describe that date, not the submitted application. For the current code, verified evidence and remaining submission work, read [README.md](README.md) and [the submission review](docs/SUBMISSION_REVIEW.md).

Reviewed: 12 November 2026. Planning target: 26 November 2026, based on Puru's statement that the presentation is in two weeks; the exact institutional deadline is not yet confirmed.

## 1. The project in plain English

AstraGuard AI is a decision-support application for a person playing the role of a spacecraft mission operator. It monitors a simulated satellite called Aurora-1. When something looks wrong, it gathers telemetry evidence, retrieves applicable procedures, compares possible causes, proposes a recovery plan, checks that plan against written constraints, and asks the operator to approve it. It then applies approved actions to the simulator and checks whether the spacecraft state actually improves.

The central research question is: **Does a tool-using, procedure-grounded agent improve diagnosis and recovery recommendations over simpler methods when different faults have similar symptoms?**

An alert answers "something is wrong." Investigation answers "which explanation fits the evidence, what should we do, and when should we ask for help?" The project must demonstrate that distinction experimentally. A strong rules system may still win on some cases; that is a valid result to report.

This is a simulation study and software prototype. Its findings will apply to the declared simulator, procedures, and benchmark, not establish readiness for real spacecraft operations.

## 2. What exists today

Puru confirmed that implementation has not started and that there is no later code to recover. The folder contains planning and submission assets, not a runnable application.

| Area | Evidence present | Work still needed |
| --- | --- | --- |
| Problem and product | Vision deck, operator journey, concept screens | Cited operator workflow and testable value proposition |
| Architecture | Components, proposed interfaces, telemetry fields | Consistent contracts, named implementation choices, actual code |
| Simulator | Channel ranges and described fault effects | Equations/state transitions, noise, eclipse, action effects, reproducibility |
| Detection | Threshold/statistical approach proposed | Implemented baselines and measured detector performance |
| Knowledge retrieval | Procedure IDs and document schema proposed | Actual procedure corpus, retrieval implementation, retrieval evaluation |
| Agent | Tools and investigation stages proposed | Real tool calls, ranked hypotheses, bounded orchestration, output validation |
| Safety and approval | Human approval described at a high level | Written rules, enforced state transitions, rejection and stale-plan handling |
| Evaluation | Metric names and proposed scenario counts | Frozen cases, scoring code, baseline results, failure analysis |
| Website and deployment | Illustrative mockups | Working application connected to the implemented backend |
| Presentation | Midterm slides, script, recordings | Final measured story, working demo, updated script and rehearsal |

There is meaningful design work to reuse. There are no measurements in this folder supporting claims of achieved accuracy, recovery success, safety, speed, or cost.

## 3. Which documents should govern the build

Use this order when the files disagree:

1. `T05_Feedback.pdf`: latest project-specific review direction. The document itself is labelled TA feedback; Sakshi supplied the substantive comments, and Mandar has no comments recorded.
2. `MidSem/submission/T-05/`: authoritative record of what was submitted.
3. `MidSem/Capstone Midsem Submission Guide.pdf`: supplied course guidance. It concerns midterm submission, not a newly verified final rubric.
4. `Plan/`: reusable design material, with scope revised in light of feedback.
5. `MidSem/v1/` and the original vision deck: historical drafts and product inspiration.

The three submitted PDFs are byte-for-byte identical to their v2 counterparts. Every substantive file inside `T-05.zip` matches its extracted counterpart, including the submitted recording. These copies are not separate completed workstreams.

## 4. Feedback translated into deliverables

| Review concern | Required response | Evidence to present |
| --- | --- | --- |
| Motivation uses uncited company revenues | Replace market-size argument with a sourced description of the operator's investigation task | A concise cited problem slide; no unsupported response-time claims |
| No case for an agent over thresholds | Use confusable faults; distinguish detection from diagnosis; compare with a fair diagnostic rules baseline | Results on the same held-out cases and a trace of an informative investigation |
| Architecture is boxes and arrows | Name model/version, tools, retrieval method, hypothesis output and validation | Runnable code, configuration and an actual investigation trace |
| Simulator assumptions are undefined | Specify state, dynamics, noise, eclipse, fault onset/severity, recovery and failure | Simulator specification, seeded runs, action-response plots |
| Evaluation is on a self-designed world | Separate development and test scenarios; vary held-out conditions; add real-data detector benchmarking | Split manifest, robustness results, separate external benchmark |
| No named real dataset | Select and verify one public telemetry benchmark with usable labels and manageable size | Dataset provenance, preprocessing, evaluation protocol and detector results |
| Gold set too narrow | Include 2-3 fault families with shared symptoms, plus normal and ambiguous cases | Frozen case list with labels, expected evidence and acceptable responses |
| "Unsafe" undefined | Write action and state constraints before scoring | Rule IDs, rejected-plan examples, raw unsafe-output and executed-action metrics |
| Human role unclear | The demo participant acts as operator; approval authorizes only the displayed plan in the simulator | Approve/reject/escalate flow, recorded actor and plan version |
| Scope too broad | Replace the 4-6/six-family promise with 2-3 carefully evaluated families | Updated scope and matching code, website, report and slides |
| Roadmap lacks owners/dates | Use dated milestones, dependencies and confirmed owners | Delivery board and honest contribution record |
| Success criteria missing | Define denominators, targets, latency and cost budgets before final evaluation | Evaluation configuration and measured results against targets |
| Mockups and architecture diverge | Show implemented features and actual evidence in the website | UI-to-backend mapping and a reproducible demo |

The feedback explicitly accepts synthetic data for recovery and real data for detector benchmarking. It does not require pretending that public datasets contain action/recovery labels.

## 5. Recommended scope for the two weeks

Build one complete workflow around **three candidate causes of a power shortfall**, drawn from the existing plans:

| Fault family | Shared symptom | Evidence to investigate | Response to validate in the simulator |
| --- | --- | --- | --- |
| Solar-array deployment fault | Low generation and battery discharge | Deployment state/history, attitude, sun exposure, corroborating power channels | Reduce nonessential load and escalate mechanical recovery unless a procedure explicitly permits an attempt |
| Sun-pointing misalignment | Low generation and battery discharge | Sun angle and attitude trends, deployment evidence, illumination context | A procedure-approved sun-pointing correction when constraints permit |
| Excessive payload power demand | Battery discharge and power stress | Generation versus demand, payload activity, current and SOC trends | Reduce the nonessential payload load |

These are proposed implementation choices, not existing functionality or a claim of physical fidelity. Start with the first two; add the third after the complete loop works. Do not replace depth with several unrelated subsystem demos.

Also include normal operation, normal eclipse, sensor noise, and missing/conflicting evidence. Eclipse is a normal context to distinguish from a fault, not a fourth promised anomaly family. Ambiguous cases should sometimes end in abstention/escalation.

Do not artificially make rules fail. Give the diagnostic rules baseline the same accessible telemetry and written constraints. Avoid exposing the injected fault name, scenario ID semantics, random seed mapping, or expected procedure to the agent. Hidden simulator truth is available to scoring only.

A single field such as `solar_array_position_pct` must not make every diagnosis trivial. Include sensor validity, missing evidence and context where justified, and disclose exactly how these variants are generated. Do not claim the task requires an LLM if the experiments do not support that claim.

## 6. Implementation contract

The website should expose this implemented loop:

`Configure scenario -> Generate telemetry -> Detect -> Investigate -> Retrieve procedures -> Rank causes -> Propose actions -> Validate -> Operator approval -> Apply simulator actions -> Verify outcome -> Save incident`

Minimum modules:

- A seeded telemetry simulator with a documented state update and separate hidden ground truth.
- A detector and a deterministic diagnostic baseline.
- A small, versioned corpus of explicitly synthetic Aurora-1 procedures, with trigger conditions, diagnostic checks, approved actions, constraints, abort conditions and provenance.
- Procedure retrieval with document IDs and supporting passages. Retrieval quality must be measured, not assumed.
- One bounded tool-using agent. Tools should cover current telemetry, recent trends, procedure search and sandboxed recovery preview. Preview must not mutate the live incident.
- Structured hypotheses that identify supporting evidence, contradicting evidence and missing information. A model's stated confidence is not a calibrated probability.
- Deterministic action validation and an approval state machine.
- Persistent incident traces and a repeatable evaluation runner.
- A web interface for telemetry, evidence, plan review, approval/rejection and post-action verification.

Model/provider/version, retrieval implementation and hosting remain open choices. Verify available services, current documentation and cost before fixing them. Select the simplest stack that can run locally and on the target host; avoid introducing several services solely to match a diagram.

Freeze field names and units before building separate modules. Existing drafts vary between `battery_voltage` and `battery_voltage_v`, `battery_soc` and `battery_soc_pct`, and communications-channel names. Define incident ID, telemetry version, procedure revision, plan ID and approval state consistently.

Safety examples to turn into explicit rules:

- Unknown commands, out-of-range parameters and actions without applicable procedure support are rejected.
- The agent cannot approve its own plan or directly execute simulator commands.
- Rejected, superseded or stale plans cannot execute; approval is bound to the displayed plan and relevant state version.
- Missing critical evidence triggers escalation rather than an unsupported action.
- Scenario-specific SOC, thermal and attitude constraints are checked before and during execution.
- An action cannot reset a fault or declare recovery merely because it was approved. Recovery follows the simulator's dynamics and must satisfy declared checks for a defined duration.

All numerical safety limits must be labelled simulator assumptions with rationale. They are not real mission operating limits.

## 7. Evaluation that can support the final presentation

Use separate development cases and a frozen test manifest. A provisional manageable starting target is 45 held-out scenarios: 10 per fault family, 5 normal/eclipse cases and 10 ambiguous/missing-evidence cases. This is a planning proposal, not a faculty requirement or sufficient statistical proof by itself. Finalize counts after a runtime pilot and before tuning against test results. Report outcomes by family and case type.

Run comparisons in this order:

1. Threshold/statistical detector, assessed separately for detection.
2. Deterministic diagnosis and procedure-selection rules using the same available evidence.
3. Retrieval-assisted LLM with a fixed telemetry summary.
4. Tool-using agent that can gather additional evidence and preview recovery.

An LLM-only ablation can be added if time and budget permit. Use consistent inputs, case splits and scoring rules. Explain differences in information access and measure the cost of additional tools.

Report:

- Detection precision, recall, false alarms and delay, with an explicit event-matching window and aggregation policy.
- Top-1 diagnosis accuracy and per-family errors; top-3 only where the candidate space makes it informative. With only three possible faults, top-3 can be trivially perfect and should not be a headline result.
- End-to-end task success with a written rubric for diagnosis, valid evidence, safe action and verified recovery.
- Retrieval relevance and whether cited passages actually support claims/actions.
- Raw unsafe recommendations, plans blocked by the validator, approval violations and unsafe executed actions as separate quantities. Blocking an unsafe recommendation does not erase it from the recommendation metric.
- Correct abstention on ambiguous cases and unnecessary abstention on answerable cases.
- Post-action stabilization, including failed recovery and escalation.
- Repeated-run consistency and robustness to held-out noise, onset and severity settings.
- p50/p95 latency, tokens, measured or estimated API cost with its basis, and failures/timeouts.

Choose numerical quality targets and latency/cost budgets after a development-only pilot, before freezing final scoring. The feedback's zero-unsafe-output objective is a target, not an achieved guarantee. Zero observed failures on a small test set must be reported with the test count and limitations.

Keep the real telemetry benchmark separate: use its own channel names, labels, splits and documented metric protocol. Do not map its anomalies to Aurora-1 fault diagnoses or imply it validates synthetic recovery. Dataset discovery and source verification are still outstanding; no external dataset was downloaded during this review.

## 8. Dated delivery sequence

This schedule assumes work starts on 12 November and the presentation is around 26 November. It must be adjusted if the exact deadline is earlier. Workstream labels describe responsibilities; named owners still need confirmation. Do not treat the old speaker assignments as technical ownership.

| Dates | Milestone and concrete evidence | Responsibility | Depends on |
| --- | --- | --- | --- |
| 12-13 Nov | Freeze scope, schema, simulator assumptions, procedure/action format, safety rules, baseline and evaluation protocol; create repository skeleton | Integration lead with simulator, agent and evaluation workstreams | Current review; confirmed tooling/access |
| 14-15 Nov | Complete one executable loop: fault -> detection -> real retrieval/tool calls -> recommendation -> approval -> action -> verification | Simulator/data, knowledge, agent/safety, product | Frozen contracts |
| 16-17 Nov | Add second confusable fault and normal eclipse; add third fault if the integrated loop is stable; implement missing-evidence escalation and fair rules baseline | Simulator/data and detection, integrated with agent | Working first loop |
| 18-19 Nov | Deploy a working website, finish traces and incident storage, run development pilot; obtain and benchmark named real telemetry subset | Product/deployment and evaluation, with data support | Stable loop; host and dataset access |
| 20 Nov | Freeze test manifest, prompt/model/procedure/simulator versions and scoring rules | Evaluation and integration | Pilot and debugging complete |
| 21-22 Nov | Run held-out comparisons, repeats and robustness tests; produce tables, plots and failure analysis | Evaluation, with all technical workstreams | Frozen test protocol |
| 23-24 Nov | Fix release blockers; document any test-informed changes and use fresh confirmation cases where needed; prepare final report, slides and code walkthrough | Integration/product and all contributors | Measured results |
| 25 Nov | Rehearse on deployed website, record short backup demo, verify fresh-machine startup and prepare Q&A | Presenter(s) and integration | Release candidate and final evidence |
| 26 Nov | Presentation target; keep this day free of planned feature work | Presenter(s) | Rehearsal |

If time slips, cut visual polish, extra fault variants and optional ablations first. Preserve two confusable families, an actual agent/tool trace, enforced approval, reproducible results, a small external detector benchmark and presentation preparation. Repeated seeds from identical settings are not independent evidence of broad coverage.

## 9. How to make the work visible and explainable

A credible final presentation should show:

1. A clearly defined operator task and why low power has several possible causes.
2. A concise architecture that matches the implemented website and code.
3. One complete live investigation with real telemetry queries, retrieved passages and a justified plan.
4. An ambiguous case that escalates, and a rejected unsafe plan.
5. A comparison table with actual held-out results and a separate real-data detector result.
6. A failed or difficult case and what it teaches us about the limitations.
7. Simulator assumptions, reproducibility information and an accurate contribution record.

For each completed module, keep a short explanation: input, output, algorithm, design choice, evidence it works and limitation. Save meaningful tool traces and experiment configurations as the build progresses. This will make the code walkthrough and questions much easier to prepare.

A useful opening explanation, to update once implemented:

> Our project studies AI-assisted spacecraft anomaly response in a controlled simulator. Several faults can produce similar power symptoms. We compare simpler rules with a procedure-grounded agent that gathers evidence, ranks causes and proposes recovery actions. An operator must approve a validated plan, and recovery is measured from the resulting telemetry. We evaluate diagnosis, grounding, abstention, safety, latency and cost, and report the simulator's limitations.

This describes the intended study. Until results exist, do not describe the agent as more accurate, safer or faster than the baselines.

## 10. File-by-file review register

All 21 substantive files originally present were inventoried. `.DS_Store` is operating-system metadata and was excluded from content review. PDF text and PowerPoint slide text/notes were extracted locally. The complete feedback page and selected submitted mockup/architecture pages were visually inspected. Both recordings were inspected through metadata and frames sampled at 90-second intervals; their audio was not transcribed or fully listened to.

| File | Role and observation |
| --- | --- |
| `T05_Feedback.pdf` | Primary corrective direction: confusable faults, named stack/data, explicit simulator/safety/operator definitions, reduced scope and measurable evaluation. |
| `Capstone Project - Teams..pdf` | Administrative register: T05 is registered as MissionOps AI in Agentic AI/RAG/Knowledge Systems; confirms Puru as team representative. Other teams' details are not needed for the build. |
| `AstraGuard_AI_Problem_Solution_Deck.pptx` | 15-slide vision and concept UI journey; includes speaker notes. Reuse the workflow, not implied evidence of a working dashboard. |
| `Plan/AstraGuard_AI_POC_Plan.pdf` | Eight-page MissionOps AI plan: one fault, tools, proposed procedure IDs, schemas, 10-day sequence and five workstreams. Useful design detail; the one-family scope is insufficient as the final project. |
| `Plan/AstraGuard_AI_Final_Product_Plan.pdf` | Nine-page ambitious plan: six families, 100-150 gold incidents, observability and deployment. Reuse evaluation principles; replace excessive breadth. |
| `MidSem/Capstone Midsem Submission Guide.pdf` | Midterm was mandatory, ungraded, and a prototype was optional. Requests 5-10 minute recording and emphasizes AI/system functionality over UI polish. Does not establish the final submission rubric. |
| `MidSem/AI_ML Sample Format.pptx` | Seven-slide sample outline covering why, what, how, roadmap, deliverables and feedback; it is not an additional implemented project asset. |
| `MidSem/v1/AstraGuard_AI_Brief_Project_Report.pdf` | Early brief report; still contains team/member placeholders. Superseded by v2/submission. |
| `MidSem/v1/AstraGuard_AI_Midsem_Presentation.pptx` | Editable 12-slide earlier deck. Do not assume its PDF is identical: its title has team details while the PDF retains placeholders. |
| `MidSem/v1/AstraGuard_AI_Midsem_Presentation.pdf` | Earlier exported deck, including title placeholders. Historical reference only. |
| `MidSem/v2/AstraGuard_AI_Architecture_Data_Evaluation_Plan.pdf` | Nine telemetry fields, component roles, scenario/metric proposals and generic Member 1-5 workstreams. No actual telemetry files, gold cases or implementation accompany it. Identical to submitted copy. |
| `MidSem/v2/AstraGuard_AI_Brief_Project_Report.pdf` | Clear problem/user/simulation boundaries, explicitly planning-stage progress and optional midterm POC. Identical to submitted copy. |
| `MidSem/v2/AstraGuard_AI_Midsem_Presentation.pptx` | Editable 13-slide deck. Slide order and printed numbering diverge: user journey precedes scope, and evaluation precedes architecture. Motivation adds company revenue figures without supplied supporting citations. |
| `MidSem/v2/AstraGuard_AI_Midsem_Presentation.pdf` | Export corresponding to submitted deck; includes six concept mockups rather than verified implementation screens. Identical to submitted copy. |
| `MidSem/v2/AstraGuard_AI_Speaker_Script.pdf` | Five-speaker script. Its slide assignments do not match the final deck order, notably slides 4-6 and 10-11. Presentation roles are not confirmed technical ownership. |
| `MidSem/v2/Screen Recording 2026-10-01 at 10.15.48 PM.mov` | Raw recording, approximately 21m13s. Early sampled frames show slides; most later sampled frames are black. Audio track exists but was not reviewed. Do not use as the final backup demo without checking playback/audio. Actual filename uses a narrow space before PM. |
| `MidSem/submission/T-05/T-05_AstraGuard_AI_Architecture_Data_Evaluation_Plan.pdf` | Authoritative submitted architecture/data/evaluation plan; identical to v2. |
| `MidSem/submission/T-05/T-05_AstraGuard_AI_Brief_Project_Report.pdf` | Authoritative submitted brief report; identical to v2. |
| `MidSem/submission/T-05/T-05_AstraGuard_AI_Midsem_Presentation.pdf` | Authoritative submitted slides; identical to v2. The architecture visually attaches Procedure RAG below the detector; the final diagram should make agent retrieval and execution/safety paths explicit. |
| `MidSem/submission/T-05/T-05_AstraGuard.MOV` | Submitted recording, approximately 24m19s. Sampled frames show the slide presentation. Longer than the midterm guide's requested 5-10 minutes. No implemented application was evident in sampled frames; this is not a full audio/video audit. |
| `MidSem/submission/T-05.zip` | Four substantive submission files plus archive metadata, all matching extracted versions. No hidden source code in the archive. |

## 11. Remaining decisions

- Exact final presentation date, institutional final rubric and submission requirements.
- Who is available to implement, review and present; named owners must be confirmed rather than invented.
- Model/API access and acceptable spend; local/deployed credential handling.
- Hosting target and persistence requirements.
- Named public telemetry benchmark after checking availability, labels and preprocessing burden.
- Final implementation stack and numerical success/latency/cost targets after a small development pilot.

The immediate engineering milestone is one genuine end-to-end incident with a trace, enforced approval, and measured post-action telemetry. It should precede further slide design or broad feature expansion.
