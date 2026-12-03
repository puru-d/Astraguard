# PROC-EPS-ST-016: Reject single-sample glitches

Revision: 1. BIRDS EPS project procedure.

## Applicability

one isolated sample far from its neighbours.

<!-- faults: out_of_family, battery_overcurrent_discharge -->

## Diagnostic checks

1. Check for other glitches in the same frame.
2. One sample with no battery-voltage effect is likely a transmission/decoding error.
3. Require the confirmation window before raising a fault.
4. Count glitches as a data-quality metric.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-16`.
