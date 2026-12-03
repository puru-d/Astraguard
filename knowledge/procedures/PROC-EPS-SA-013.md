# PROC-EPS-SA-013: Cross-check a panel thermistor

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel temperature that disagrees with sunlight exposure.

<!-- faults: panel_over_temperature, stuck_sensor, out_of_family -->

## Diagnostic checks

1. Compare the reading with the panel's own current: a lit face warms, a dark face cools.
2. Compare with neighbouring faces at the same time.
3. Look for jumps between two values or a constant code (sensor fault).
4. If the thermistor is judged faulty, mark it unreliable and use neighbours for thermal estimates.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the thermistor is judged trustworthy or not.

Escalate if: several thermistors fail together (shared reference or ADC).

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-13`.
