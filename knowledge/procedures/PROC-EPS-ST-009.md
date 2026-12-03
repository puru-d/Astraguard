# PROC-EPS-ST-009: Check ADC reference drift

Revision: 1. BIRDS EPS project procedure.

## Applicability

several channels on one ADC shift together.

<!-- faults: out_of_family, stuck_sensor, battery_undervoltage -->

## Diagnostic checks

1. Dark-level panel voltages should stay near 1.25-1.35 V.
2. If all dark levels drift by the same percentage, the ADC reference moved.
3. Battery voltage on the PIC16F1789 ADC drifts too, which can fake an undervoltage.
4. Correct with a common scale factor while investigating.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-09`.
