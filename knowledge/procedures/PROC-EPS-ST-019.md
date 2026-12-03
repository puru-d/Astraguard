# PROC-EPS-ST-019: Decode check after a format change

Revision: 1. BIRDS EPS project procedure.

## Applicability

many channels look wrong from one capture onward.

<!-- faults: out_of_family, stuck_sensor -->

## Diagnostic checks

1. Check for a telemetry format or decoder change.
2. Decode one frame by hand from raw hex.
3. Compare with decoded values.
4. Fix the decoder before raising hardware faults.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-19`.
