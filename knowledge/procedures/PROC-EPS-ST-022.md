# PROC-EPS-ST-022: Weekly sensor health review

Revision: 1. BIRDS EPS project procedure.

## Applicability

routine.

<!-- faults: stuck_sensor, out_of_family -->

## Diagnostic checks

1. Per satellite and channel, compute the fraction of invalid, frozen or glitched samples.
2. Compare with last week.
3. List channels that got worse.
4. Close recovered items on the unreliable list.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-22`.
