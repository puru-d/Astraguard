# PROC-EPS-BC-012: Check for regulator oscillation

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery current flips between charge and discharge in sunlight.

<!-- faults: charge_path_fault, out_of_family -->

## Diagnostic checks

1. Check if flips follow the spin (generation changes face to face).
2. Spin-driven = normal.
3. Faster flips with no panel change = regulator instability.
4. Report to the EPS team.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-12`.
