# PROC-EPS-ST-014: Spot a sensor gain error with the energy balance

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery current doesn't match the expected balance in sunlight.

<!-- faults: out_of_family, stuck_sensor -->

## Diagnostic checks

1. Compute residual = measured Ibatt − (eclipse load − 1.14 × total panel current).
2. Correlate it with each panel's current.
3. Strong correlation with one panel = that panel's gain is wrong.
4. A constant residual = battery sensor offset.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-14`.
