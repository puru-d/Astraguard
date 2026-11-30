> Archived Aurora v1 experiment documentation. The primary application is now BIRDS EPS v2; see [EPS_MIGRATION.md](EPS_MIGRATION.md) and [EPS_RAG.md](EPS_RAG.md). These earlier results remain preserved.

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

Normal, eclipse and ambiguous variants are evaluation contexts. The three implemented fault families remain deployment, pointing and excess demand.

## Actions and approval

`reduce_payload` caps the nonessential payload at 40 W; it does not reduce the 300 W base demand or repair the array. `safe_sun_pointing` begins the specified angle correction. No redeployment, battery replacement or unrestricted command tool exists.

The investigator can preview actions on a deep clone. Preview does not advance live time, change the live state or consume the live random stream. Procedure applicability and observed-state policy are checked before preview and again immediately before execution.

Execution requires a valid plan, matching plan ID and state version, explicit operator name and approval. Rejection executes nothing. Replayed, stale or superseded approvals are rejected. The prototype uses a process-local lock; deploy a single worker until database-transaction concurrency controls are added.

## Recovery definition

After 180 seconds, every sample in the final 30-second window must have valid power evidence, SOC >=25% and generation minus demand >=-25 W. The tolerance accommodates sensor noise. This is power stabilization, not proof of fault repair or mission restoration. Simulator SOC and thermal safety checks are also applied before command execution.

## Known simplifications

Single faults, no orbital dynamics, idealized illumination, fixed battery capacity, limited thermal behaviour, no actuator saturation/degradation, no real operator identity, and no independent physics validation. A successful result is conditional on this model. Severe noise or fault settings can prevent a stabilizing forecast, in which case escalation is appropriate.
