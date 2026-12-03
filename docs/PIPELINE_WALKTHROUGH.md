# One dead-panel investigation, from worksheet to reviewed response

This example uses **Dead solar panel**, held-out recording **TSURU_2021-04-20**, seed **42**, initially received through **1,800 recorded seconds**. Pause replay to inspect this exact snapshot; automatic playback otherwise continues beyond it.

## Recording and intervention

The recording is a worksheet in `eps_guard_v/raw/TSURU.xlsx`. Its sample interval is ten seconds. The initial prefix contains 181 timestamps including time zero. Each timestamp has eighteen measured channels: voltage/current/temperature for five panel faces and the battery. Raw sensor codes and engineering values in the Excel sheet are two representations of the same measurements.

The experiment generator changes a copy of the recording. For this seed it selects the −X face (`mx`) and introduces its open-circuit-like disturbance from index 13, approximately 130 seconds. Voltage is driven close to zero, current is held at 18.64 mA, and battery current is adjusted during sunlight to represent lost supply. The generator retains intervention truth and the clean recording internally; investigator observations do not expose them.

At t=1800 s, the original −X voltage was 1.32173 V, while the modified replay reads approximately 0.0047645 V. The received measurements are cleaned on the prefix. Panel source voltages are converted from millivolts to volts and invalid sensor values are marked missing. We start from uncleaned engineering amplitudes so a batch spike mask cannot bring a future neighbor into the current observation.

## Measurements and 43 features

| Component at t=1800 s | Voltage (V) | Current (mA) | Temperature (°C) |
|---|---:|---:|---:|
| +Y | 1.32326 | 13.98 | 14.73 |
| +X | 1.28053 | 0.00 | 1.97 |
| −Z | 1.29579 | 4.66 | 13.07 |
| −X, modified | 0.00476 | 18.64 | 8.74 |
| +Z | 1.28968 | 4.66 | −1.36 |
| Battery | 4.12 | 222.34 | 5.28 |

This endpoint is in eclipse; positive battery current means discharging. Earlier received rows include sunlight. The fault finding uses that earlier sunlight evidence rather than interpreting dark-orbit behavior alone.

One feature row is produced per received timestamp, using that row and its preceding history:

| Group | Count |
|---|---:|
| Current measurements | 18 |
| Ten-minute panel voltage/current peaks | 10 |
| Each panel's peak-voltage ratio to its four siblings | 5 |
| Five-minute battery voltage/current means | 2 |
| Illumination and time since eclipse transitions | 3 |
| Supply/current-balance and temperature relationships | 5 |
| Total | 43 |

Thus 181 measurement rows produce 181 × 43 model inputs. At this snapshot, −X peak voltage is about 0.004793 V; the median of its siblings' peaks is 5.3457 V, giving a peak ratio near 0.000897. Battery current is currently 222.34 mA, whereas its five-minute average is about 66.16 mA. These features express persistence and relationships that a single instantaneous reading cannot establish. Startup windows use only available history.

## Two detection paths

`astraguard/eps_backend.py:hybrid()` runs engineering rules and the saved virtual-sensor detector on the same received frame. `eps_guard_v/src/eps_guard/ml.py` builds features and scores prediction residuals.

Eighteen gradient-boosted models predict each measured channel from permitted features excluding its own target. Residuals are smoothed and scaled by clean out-of-fold residual behavior. The maximum channel score gives the anomaly score and its channel gives attribution.

For this exact snapshot:

```text
latest ML score:       3.153883
calibrated threshold:  1.021465
attributed channel:    mx_voltage_v
latest point flag:     true
```

This score is neither volts nor a probability. Sustained exceedances become generic `out_of_family` ML events. A configured confirmation duration is separate from a single point flag.

The `dead_panel` rule compares trailing sunlit panel peaks, coverage and persistence. It identifies a candidate `panel_open_circuit` on −X voltage/current, with a confirmed event covering approximately 12.0–28.5 minutes of the received history. The rule supplies a specific candidate, while ML supplies unusualness and attribution. Overlapping duplicate ML alerts are suppressed when a rule already explains the interval.

## Evidence becomes a query

`build_incidents()` groups related events and runs supporting/contradicting checks. In this example, −X temperature still varies with sunlight while its current stays constant. The catalogue supplies component vocabulary and possible explanations; these remain hypotheses.

`eps_guard_v/src/eps_guard/incidents.py:_rag_query()` combines:

```text
fault title + affected channel + component vocabulary
+ observed supporting checks + candidate explanation
+ request for causes, diagnostic steps and response guidance
```

It stores the text as `incident.rag_query`. There is no direct conversion of the numeric score 3.154 into a named fault or a PDF identifier.

Clicking **Investigate incident** pauses playback. In OpenAI RAG mode, Python selects the leading observed incident and searches its query and fault terminology. Deep Agents can formulate additional queries after inspecting the same observations. Deterministic mode follows explicit code and performs real retrieval without an LLM.

## Query, chunks and plan

Semantic retrieval embeds the query with the same model used for the corpus, compares it with the saved local vectors by cosine similarity, and applies declared ranking/diversity/authority controls. Matching chunks carry exact IDs, text, source/revision and PDF page where available. The library also exposes the preserved lexical baseline and BM25-plus-embedding comparison.

The investigator receives current measurements, trends, detector evidence and retrieved chunks. Proposed procedure IDs refer to team-authored experiment SOPs; evidence IDs refer to actual returned chunks. NASA passages are engineering references, not flight-command authorization.

A valid plan might propose `derate_panel` for `mx_voltage_v`. A cautious OpenAI answer may instead escalate while retaining the candidate diagnosis. Retrieval success alone does not establish that an action should execute.

## Approval and outcome

Independent checks verify the cited SOP, retrieved evidence, diagnosis/action pairing, valid target channel and compatible read-only response preview. If a plan awaits approval, replay remains paused. The operator decision must match both the current plan ID and state version.

For panel derating, approval acknowledges reduced power capacity. Faulty voltage/current readings persist; hardware repair is not claimed. Other supported inserted disturbances can decay toward the clean recording according to explicit idealized response assumptions. The post-response detector checks recent evidence; recovery requires clear ML flags throughout the final 180-second window.

Real recordings permit advisory output only. The application exposes no execution tool to the LLM. Saved data, local tool traces, SQLite audit events and optional LangSmith spans provide different parts of the evidence trail.

## Code map

| Connection | File / function |
|---|---|
| Worksheet reading and unit normalization | `eps_guard_v/src/eps_guard/loader.py`, `schema.py` |
| Prefix, intervention and hybrid detector | `astraguard/eps_backend.py` |
| Features and virtual sensors | `eps_guard_v/src/eps_guard/ml.py` |
| Engineering rules and limits | `eps_guard_v/src/eps_guard/rules.py`, `eps_guard_v/config/eps.yaml` |
| Fault vocabulary and query generation | `eps_guard_v/config/faults.yaml`, `incidents.py:_rag_query()` |
| Retrieval and embedding cache | `astraguard/eps_knowledge.py`, `embeddings.py` |
| Investigation tools and model calls | `astraguard/eps_investigation.py` |
| Independent policy and approval | `astraguard/eps_safety.py`, `eps_service.py` |
| Browser playback and chart | `web/app.js` |
| Optional cloud spans | `astraguard/observability.py` |

## Human review of non-executable recommendations

Current v2.1 reports also contain a structured SOP/chunk rationale. The UI displays the actual retrieved document title and passage alongside the investigator's interpretation. A monitoring, escalation or blocked report requires a named acknowledgement before replay resumes; this never approves or executes a response. Acknowledgement and action approval are separate, plan/version-bound audit events. See [human review](HUMAN_REVIEW.md).
