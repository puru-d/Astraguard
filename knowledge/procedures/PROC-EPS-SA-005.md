# PROC-EPS-SA-005: Track a dead panel for spread to siblings

Revision: 1. BIRDS EPS project procedure.

## Applicability

one panel failed; others still healthy.

<!-- faults: panel_open_circuit, panel_degradation -->

## Diagnostic checks

1. Each week, trend every remaining panel's sunlit peak voltage and peak current.
2. Flag any panel whose peak falls more than 10 % below its own baseline.
3. Compare with the failure history of the fleet (the dataset reports panel failures on two BIRDS-3 satellites).
4. Look for a shared cause such as the same harness side or thermal extremes on that face.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: a monitoring entry exists for each remaining panel.

Escalate if: any sibling starts to step down.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-05`.
