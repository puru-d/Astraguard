# Human review and source-linked recommendations

Every completed investigation has a human decision appropriate to its report.
This applies to Deterministic, OpenAI RAG and Deep Agents modes.

| Report state | Human step | Effect |
|---|---|---|
| awaiting_approval | Enter operator name, Approve or Reject | Approval rechecks policy and preview, then applies a simulated response. Rejection applies none. |
| monitoring | Enter reviewer name, Acknowledge report | Records review only; authorizes no action. |
| escalated | Enter reviewer name, Acknowledge report | Records that the escalation was reviewed; does not resolve the cause or execute anything. |
| blocked | Enter reviewer name, Acknowledge report | Records review of the blocked proposal; it remains blocked and cannot execute. |

Replay pauses during investigation and for either human step. Acknowledgement
does not automatically resume playback. The operator may resume explicitly;
receiving new telemetry clears the current report and review receipt. The audit
event remains stored. A new investigation has a new plan ID and requires its own
review. Already closed action outcomes cannot be replayed as new approvals.

## Sources visible in the response

New plans contain `recommendation_basis`: an actual retrieved SOP procedure ID,
one of its cited chunk IDs, and the investigator's explanation of how that passage
supports the action, monitoring or escalation recommendation.

The **Why this recommendation?** section resolves the document title and passage
from the retrieval results. The model does not supply those displayed titles or
quoted source bodies. It shows:

- The real retrieved document title, SOP ID and chunk ID.
- **Investigator's interpretation**, clearly labelled as an explanation.
- **Read the retrieved passage**, containing the exact source text.

New reports must supply a linked rationale. Independent checks reject a missing
rationale, invented/unretrieved chunks, unrelated procedure/chunk pairs and basis
IDs that are absent from the plan's citations. One bounded model revision is
available after policy feedback; the final policy still decides whether a plan
is acceptable. This proves citation linkage, not automatic semantic entailment or
expert correctness. A human should compare the explanation with the passage.

The prompt asks the model to name the document in its summary and distinguish
its interpretation from instructions explicitly written in the source. NASA
references remain engineering background; retrieved team-authored experiment
SOPs govern eligible simulated responses. A missing-data escalation can cite
EPS-OPS-UNKNOWN without inventing an action to reach human approval.

Older saved plans remain readable. If they predate the structured rationale,
the UI says no verified structured rationale is available and retains their
original cited documents rather than fabricating a historical explanation.

## Implementation

- `astraguard/eps_schemas.py`: recommendation-basis and acknowledgement contracts.
- `astraguard/eps_investigation.py`: v2.1 prompt, structured explanation and actual
  retrieved-source projection.
- `astraguard/eps_safety.py`: source linkage checks; existing action restrictions
  still apply. Old saved plans can be read without the new field.
- `astraguard/eps_service.py`: `acknowledge()`, plan/version binding, duplicate and
  stale-review rejection, replay hold, and local audit persistence.
- `POST /api/incidents/{id}/acknowledge`: named report review only.
- `POST /api/incidents/{id}/decision`: separate action approval/rejection.
- `web/app.js`: source display, separate review controls and paused playback.

Acknowledgement never calls `decide()`, adds executions, changes detector values,
clears a policy failure or claims recovery. Actionable plans cannot use it as a
substitute for an execution decision. Original recordings remain advisory.

## Prompt clarification

`operating_mode=controlled_experiment` permits eligible simulated SOP responses,
although the underlying telemetry was recorded on orbit. `recording_advisory`
permits advisory output only. The v2.1 prompt makes this distinction explicit.
Unavailable SOC/payload/attitude measurements alone do not add prerequisites for
an otherwise supported bounded simulation; uncertainty needed for a diagnosis
still warrants escalation. No action is invented merely to display approval.

## Verification and presentation trial

69 Python and 18 JavaScript behavior tests passed. Tests cover monitoring,
escalation, blocked and real-recording review; stale/duplicate requests; no
execution from acknowledgement; source matching; escaped quotes/explanations;
and review receipt reset after new telemetry or a replacement investigation.

Three bounded live checks are preserved in
`reports/human_review_live_smoke_v21.json`. RAG degradation proposed `derate_panel`
and reached awaiting_approval. RAG control diagnosed normal but conservatively
escalated; that outcome was retained, not changed to appear successful. Deep
Agents missing-data diagnosis was unknown with escalation. Both no-action reports
were acknowledged in isolated temporary stores without any execution. These are
integration smoke checks, not an accuracy benchmark or proof that all fresh model
calls choose the ideal recommendation. No simulated actions were approved.

Try Healthy control + Deterministic baseline to exercise monitoring, or Missing
evidence + any investigator to exercise escalation. Inspect the named source and
passage, enter a reviewer name, acknowledge, then resume explicitly. Use Dead or
Degraded solar panel to exercise the separate action-approval path when a valid
action is proposed. Model outputs can still differ across calls.

The isolated saved-evaluation reference package and its frozen reports are
unchanged. Their v3 experiment scores are not current live v2.1 prompt scores.
Interactive browser visual verification remains for the user's trial.
