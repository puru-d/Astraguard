# PROC-EPS-ST-024: Bound an unknown value with redundancy

Revision: 1. BIRDS EPS project procedure.

## Applicability

a key value is unavailable.

<!-- faults: stuck_sensor, charge_path_fault -->

## Diagnostic checks

1. List every channel that constrains it (energy balance, voltage trend, temperatures).
2. Compute a range, not a point.
3. Plan with the pessimistic end.
4. Note the uncertainty in the incident.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-24`.
