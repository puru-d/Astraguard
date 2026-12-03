# PROC-EPS-ST-004: Estimate battery current when its sensor is suspect

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery current frozen or implausible.

<!-- faults: stuck_sensor, charge_path_fault, battery_overcurrent_charge -->

## Diagnostic checks

1. In sunlight estimate Ibatt ≈ eclipse load − 1.14 × total panel current.
2. In eclipse assume ~250 mA unless a scheduled load is on.
3. Cross-check with the battery voltage trend (rising = charging).
4. Use the estimate for budgeting until the sensor is trusted.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-04`.
