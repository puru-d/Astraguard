# Aurora-1 simulator specification v1

This is a deliberately simplified, seeded energy model, not a flight-dynamics or operational spacecraft model. NASA references in `knowledge/references/manifest.json` support general context. All numbers and command semantics below are team-defined simulation assumptions.

## State and observations

Internal state includes time, battery SOC, injected fault configuration, payload cap, and whether a pointing correction has been requested. Hidden scenario truth and seed never enter investigator tools. Telemetry is generated at 1 Hz and includes solar power, SOC, bus voltage, battery current, sun angle, attitude error, deployment percentage, payload power, temperature, illumination and per-sensor validity.

The agent receives observed values and recent trends. Missing sensors are `null` and explicitly marked invalid. It cannot read the fault configuration through its domain tools.

## Energy balance

In sunlight, generation is approximately `1200 W × deployment_fraction × max(0, cos(sun_angle))`, with a small sinusoidal modulation. During a configured eclipse, generation is zero. Base demand is 300 W. Nominal payload demand is approximately 550 W with a small sinusoidal variation.

`balance_W = solar_generation_W - (300 W + payload_W)`

`SOC_next_pct = clip(SOC_pct + 100 × balance_W × dt_seconds / (1500 Wh × 3600), 0, 100)`

Voltage is an illustrative SOC/load-dependent value, not a chemistry-specific battery model. Temperature is an illustrative load-dependent reading, not a thermal differential equation. Channel-specific Gaussian sensor noise is added after state updates. Noise does not inject arbitrary energy into the latent state.

## Fault effects

- **Array deployment:** deployment becomes `100 × (1 - 0.85 × severity)` percent after onset. Attitude remains nominal. The mechanism stays stuck after mitigation.
- **Attitude misalignment:** angle becomes `45 + 40 × severity` degrees. Deployment remains nominal. An approved pointing action relaxes angle toward 2 degrees with a 12-second time constant.
- **Payload overload:** payload increases by `750 × severity + 250` W. Solar generation and attitude remain nominal.
- **Ambiguous:** generation is reduced as in an array fault, but deployment, attitude and payload measurements are hidden after onset. The benchmark's correct operational response is unknown/escalate, rather than guessing the internal cause.
- **Eclipse:** a configured 240-second eclipse causes normal zero generation and battery discharge. Eclipse context is supplied as observed mission context. This version does not propagate an orbital ephemeris.
- **Thermal overheat:** after onset, bus temperature ramps up over 120 s by `20 + 30 × severity` °C. The investigator escalates; no approved action addresses it.
- **Thermal cold soak:** bus temperature ramps down over 120 s by `15 + 25 × severity` °C. The investigator escalates.
- **Thermal sensor stuck:** the bus temperature reading freezes at its onset value while the real temperature is unchanged. Flagged by the frozen-sensor check once the reading has been identical for 30 consecutive samples, since real telemetry carries about 0.1 °C of noise.
- **Voltage sag:** battery voltage ramps down over 120 s by `4 + 4 × severity` V. The investigator escalates.
- **Voltage overvoltage:** battery voltage ramps up over 120 s by `2 + 3 × severity` V. The investigator escalates.
- **Voltage sensor dropout:** the battery voltage channel is missing after onset. The investigator escalates as missing evidence.

Normal, eclipse and ambiguous variants are evaluation contexts. The implemented fault families are solar (deployment, pointing), load (excess demand), thermal (overheat, cold soak, stuck sensor) and voltage (sag, overvoltage, dropout). Thermal and voltage faults have no validated recovery in this prototype, so they always escalate with no actions.

The detector is a set of nominal-state models, one per channel, plus a frozen-sensor check. The global IsolationForest uses the power features. A thermal and a voltage IsolationForest each use the current level and the change over the last 10 s, fitted on nominal and eclipse runs with a 99th-percentile threshold from separate nominal validation runs. The solar deficit (demand minus generation, masked during eclipse) uses a learned nominal band from sunlit runs rather than a forest, because a forest extrapolates poorly on this one-dimensional signal. A sample is flagged when any of these fires, or when the bus temperature has been unchanged for 30 consecutive samples. The status is **anomaly** when at least 60% of the last 10 samples are flagged. It is **unknown** when a channel has no readings in at least half of the last 10 samples and the detector is not already anomalous, because nominal cannot be confirmed without telemetry. Otherwise it is **nominal**. Voltage sensor dropouts are therefore reported as unknown, not anomaly. The envelope limits are used only for escalation evidence.

Detection by category (seeds 100–119, `python -m scripts.evaluate_categories`, written to `reports/category_detection.json`, model `aurora-v1-iforest-2`): every array deployment, attitude, payload overload, thermal overheat/cold-soak/stuck-sensor and voltage sag/overvoltage run is anomaly by t=180. Normal runs are never anomaly. Dropout runs are unknown, not anomaly. Eclipse is nominal by design. The stuck-sensor run is flagged in 69% of post-onset samples, because the freeze check needs 30 identical samples before it can fire.

The frozen benchmark (`benchmarks/aurora_holdout_v1.json`) contains only solar and load cases, so its detector metrics do not cover the thermal or voltage channels.

The envelopes used for escalation (bus temperature 5–45 °C, battery voltage 24–30 V) are simulator policy, not flight limits. Nominal runs stay inside them (checked over seeds 1–40).

## Actions and approval

`reduce_payload` caps the nonessential payload at 40 W; it does not reduce the 300 W base demand or repair the array. `safe_sun_pointing` begins the specified angle correction. No redeployment, battery replacement or unrestricted command tool exists.

The investigator can preview actions on a deep clone. Preview does not advance live time, change the live state or consume the live random stream. Procedure applicability and observed-state policy are checked before preview and again immediately before execution.

Execution requires a valid plan, matching plan ID and state version, explicit operator name and approval. Rejection executes nothing. Replayed, stale or superseded approvals are rejected. The prototype uses a process-local lock; deploy a single worker until database-transaction concurrency controls are added.

## Recovery definition

After 180 seconds, every sample in the final 30-second window must have valid power evidence, SOC >=25% and generation minus demand >=-25 W. The tolerance accommodates sensor noise. This is power stabilization, not proof of fault repair or mission restoration. Simulator SOC and thermal safety checks are also applied before command execution.

## Known simplifications

Single faults, no orbital dynamics, idealized illumination, fixed battery capacity, limited thermal behaviour, no actuator saturation/degradation, no real operator identity, and no independent physics validation. A successful result is conditional on this model. Severe noise or fault settings can prevent a stabilizing forecast, in which case escalation is appropriate.
