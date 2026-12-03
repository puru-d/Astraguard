# PROC-EPS-ST-007: Detect stale software frames

Revision: 1. BIRDS EPS project procedure.

## Applicability

all channels repeat the previous frame for a few samples.

<!-- faults: stuck_sensor, out_of_family -->

## Diagnostic checks

1. Compare whole frames with the previous one.
2. Identical frames point to on-board software repacking old data, not sensors.
3. Remove repeated frames before detection.
4. Escalate if repeats grow longer.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-07`.
