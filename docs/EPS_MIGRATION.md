# BIRDS EPS integration and migration

The primary application now uses the colleague's EPS Guard detector family. The original Aurora simulator and Isolation Forest are retained as reproducible legacy experiments; the v2 service never loads `aurora_detector.joblib` or NASA SMAP/MSL models.

## Data and learning

Four BIRDS Excel workbooks contain 50 capture sheets. The supplied clean-pool split has 20 training recordings and 14 disjoint held-out recordings. It splits recording sheets, not entire satellite workbooks, and the test backgrounds are all from TSURU. It does not establish unseen-satellite generalization.

Raw/engineering channel cleaning, the engineering rule engine, fault injection and incident evidence checks come from EPS Guard. Measurements comprise 15 panel channels and three battery channels. Negative battery current means charging. The implementation never fabricates payload demand, attitude, deployment percentage or state of charge.

Three unsupervised approaches are compared: Isolation Forest, PCA reconstruction error and virtual sensors. The last approach fits eighteen HistGradientBoostingRegressor models using features that exclude their own target channel. Grouped out-of-fold residuals calibrate per-channel residual scales. Thirty-sample trailing smoothing suppresses short prediction errors. The maximum scaled residual is the ML anomaly score and its channel provides attribution. Rule events remain the primary interpretable fault candidates; unexplained ML events supplement them.

The original saved models were made with scikit-learn 1.7.2 and a Conda-specific `_loss` module name. The reproduction script explicitly remaps that module for this trusted artifact, re-scores the original saved virtual model and verifies the reported aggregate results. Operational v2 models are freshly fitted under the locked environment; they do not depend on this compatibility remapping. Runtime rejects a scikit-learn version mismatch or altered model checksum.

## Batch reproduction

| Model / mode | Fault recall | Event precision | Benign runs with alarm |
|---|---:|---:|---:|
| Rules | 92.1% | 100% | 0% |
| Supplied virtual hybrid | 94.0% | 99.7% | 2.4% |
| Retrained past-only-load virtual hybrid | 94.0% | 99.7% | 2.4% |

The benchmark has 266 fault runs and 42 benign runs on fourteen held-out source recordings. Repeated injections share source telemetry and hand-authored fault mechanisms. Type matching uses the contributed scorer and its 20-minute lag allowance; supporting symptom events count as correct events in event precision. Attribution is scored among detected faults. These conventions must accompany any presentation of the metrics.

The isolated virtual model remains weaker than the hybrid. The operational default is rules plus virtual sensors; claiming a 94% result for ML alone would be incorrect. `models/eps_v2/comparison.csv` retains the standalone and comparator results, including poor Isolation Forest performance.

## Causal replay and integration

The service rebuilds cleaning and illumination features on the received prefix. The ML load estimate uses only earlier eclipse readings. It runs the trained virtual model at every detection update, unlike the contributed live replay's rules-only implementation. Tests modify all unseen future readings and verify identical current observations, feature values and detector output.

Batch preprocessing and an arriving-prefix workflow are not interchangeable: short-run smoothing, outlier checks and confirmation windows can delay or revise evidence. The supplied batch metrics therefore remain separate from the chronological integration report.

The frozen `benchmarks/eps_replay_v2.json` defines 26 integration probes across two test recordings. Each begins at 300 seconds and advances in 300-second steps, stopping at the first confirmed alarm or end of recording. Unplaceable injections are reported explicitly. The deterministic investigator then runs on that prefix; compatible responses require operator approval and are rechecked afterward. Early generic anomalies can correctly trigger escalation before a specific physical cause becomes diagnosable. See `reports/eps_integration.json` for actual counts and misses; it is not a substitute for the larger injected batch benchmark.

## Investigation and policy

All diagnosis enums, prompt examples, telemetry tools, procedures and allowed actions now use the EPS vocabulary. The deterministic baseline consumes observed incident evidence. OpenAI RAG receives fixed context. Deep Agents can request observed channels, trends, detector evidence, procedure retrieval and response previews within a bounded tool loop. No agent can execute a response.

Independent policy enforces retrieved source IDs, applicable team SOPs, measured target channels, fault/action consistency and no action alongside escalation. Original real recordings cannot execute responses. Approval is bound to both plan ID and incident state version. Advancing telemetry invalidates a pending plan, a replacement investigation invalidates the previous plan, and an accepted/rejected plan cannot be replayed.

Response previews are read-only. Actual response simulation requires an explicit operator decision. Every decision and approved response is audited in a separate EPS SQLite database. The UI distinguishes current measurements, detector evidence, retrieved documents, proposed response, policy verdict, operator decision and observed experiment outcome.

## Response assumptions

Derating an open/degraded panel and reviewing a charge path are mitigation acknowledgements: they do not restore readings or prove a repaired circuit. Other supported injected responses decay the disturbance toward the hidden original recording with an idealized three-minute time constant. The investigator cannot read that original recording, but the experimental environment uses it to model the response.

After an approved response, the service advances up to twenty recorded minutes and checks recent detector events and ML residuals. The outcome explicitly states simulation-only and `fault_repair_claimed=false`. This is not a validated spacecraft digital twin or proof that an actual flight command would work. Close-to-end recordings cannot preview a response without enough follow-up data.

## Preserved work and verification

Original Aurora model files, frozen 50-case benchmark, reports and OpenAI comparison/repeatability traces are retained. `astraguard/legacy_api.py` serves the old API; its UI is archived in `web/legacy/`. The hosted recorded explorer remains an earlier Aurora artifact and has not been republished as a live EPS application.

The copied EPS repository's Git metadata is preserved locally at the ignored `data/runtime/eps_guard_v_git_backup` path. Its source and reproducibility artifacts are ordinary files in the main repository, avoiding an embedded-repository link that colleagues could not clone. The contributor's processed-data ignore rule was removed because these supplied artifacts are now required runtime/reproduction inputs.

Primary tests are `tests/test_eps_workflow.py`; original workflow tests now target `legacy_api` where appropriate. See `docs/EPS_VALIDATION.md` for the final commands and outcomes. Docker and editable installation include the contributed detector package and necessary data; copied virtual environments, secrets and nested Git metadata are excluded.
