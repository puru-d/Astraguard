# PROC-EPS-ST-015: Measure the battery current sensor offset

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery current looks shifted in sunlight and eclipse.

<!-- faults: battery_overcurrent_charge, out_of_family, charge_path_fault -->

## Diagnostic checks

1. ACS722: negative = charging, positive = discharging.
2. In a stable eclipse it should read the known load (~250 mA).
3. A fixed difference is the offset.
4. Subtract it and recheck charge alarms; escalate if it changes with temperature.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-15`.
