# PROC-EPS-SA-012: Check spin rate when one face runs hot

Revision: 1. BIRDS EPS project procedure.

## Applicability

one face hotter than usual while others are cooler.

<!-- faults: panel_over_temperature -->

## Diagnostic checks

1. Estimate the spin period from the panel current oscillation (about 120 s for 3 deg/s).
2. A longer period means each face stays lit longer and heats more.
3. If the spin has slowed markedly, warn attitude operations.
4. Re-check temperatures in the next capture.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: spin period is recorded.

Escalate if: spin stops or the same face stays sun-pointing.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-12`.
