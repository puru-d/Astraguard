# PROC-EPS-BD-007: Compute eclipse depth of discharge

Revision: 1. BIRDS EPS project procedure.

## Applicability

planning an eclipse with extra loads.

<!-- faults: battery_undervoltage, battery_overcurrent_discharge -->

## Diagnostic checks

1. Pack is 3S2P Eneloop 2000 mAh, ~4000 mAh nominal.
2. Normal use is ~250 mA for up to ~36 min ≈ 150 mAh (<4 %).
3. Add each extra load as current × duration.
4. Compare with the allowed depth of discharge using measured capacity if known.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_discharge.md`, **Battery discharge and voltage procedures**, entry `BD-07`.
