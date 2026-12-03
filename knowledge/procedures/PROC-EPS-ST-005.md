# PROC-EPS-ST-005: Check for current-sense amplifier supply loss

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel current reads one constant value equal to its eclipse offset.

<!-- faults: stuck_sensor -->

## Diagnostic checks

1. The LMP8640 needs its own supply; without it the output sits at a fixed level.
2. Check other channels on the same rail.
3. One channel affected points to a single amplifier or input.
4. Ask whether the sensor rail may be power-cycled by procedure.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-05`.
