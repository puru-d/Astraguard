# PROC-EPS-ST-020: Handle a current sensor at full scale

Revision: 1. BIRDS EPS project procedure.

## Applicability

a current reading at its maximum code.

<!-- faults: out_of_family, battery_overcurrent_discharge, battery_overcurrent_charge -->

## Diagnostic checks

1. Saturation means the true value is at least that large.
2. Check battery voltage for a matching sag or rise.
3. If voltage confirms it, treat it as a real high current.
4. If not, suspect the sensor.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-20`.
