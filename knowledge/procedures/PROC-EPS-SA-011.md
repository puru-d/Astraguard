# PROC-EPS-SA-011: Investigate a panel over-temperature

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel temperature above the fleet's healthy maximum (about +50 deg C).

<!-- faults: panel_over_temperature -->

## Diagnostic checks

1. Check how long the face was lit before the peak using its current channel.
2. Check the capture's eclipse fraction; a fraction far below the usual 30-45 % means a high beta-angle season.
3. Compare with the other faces' peak temperatures in the same capture.
4. If the face was lit less than half the time but is far hotter than all others, suspect local heating or a bad thermistor.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the high temperature is explained by sunlight or flagged as abnormal.

Escalate if: unexplained and repeating.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-11`.
