# PROC-EPS-SA-015: Find the face behind a missing power share

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery charges less than expected in sunlight.

<!-- faults: panel_open_circuit, panel_degradation, charge_path_fault -->

## Diagnostic checks

1. Compute each panel's share of total sunlit current per capture.
2. Compare shares with the satellite's healthy baseline.
3. The face whose share has dropped is the suspect.
4. If no single face dropped but total current is low, consider sun angle, season, or a charge-path problem (BC-05).

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: a suspect face is named or a single-face fault is excluded.

Escalate if: total generation dropped with no face to blame.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-15`.
