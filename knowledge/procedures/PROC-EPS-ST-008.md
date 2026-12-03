# PROC-EPS-ST-008: Handle invalid battery temperature codes

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery temperature raw code FF or 00.

<!-- faults: stuck_sensor, battery_cold_charging, battery_over_temperature -->

## Diagnostic checks

1. Treat FF and 00 as invalid, not real temperatures.
2. Mask them before thermal rules run so they don't trigger cold-charging or over-temperature alarms.
3. Count invalid samples per capture.
4. Flag the thermistor chain if most samples are invalid.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-08`.
