# PROC-EPS-ST-018: Check timestamp gaps

Revision: 1. BIRDS EPS project procedure.

## Applicability

an alarm near a gap in sample times.

<!-- faults: out_of_family, extended_eclipse -->

## Diagnostic checks

1. Expected spacing is 5 s (BIRDS-3) or ~10 s (Tsuru).
2. A gap can make an eclipse look longer or a change look instant.
3. Don't compute durations across gaps.
4. Mark gappy captures as lower confidence.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-18`.
