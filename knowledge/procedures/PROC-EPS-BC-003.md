# PROC-EPS-BC-003: Run the energy balance check

Revision: 1. BIRDS EPS project procedure.

## Applicability

suspected charge path fault.

<!-- faults: charge_path_fault, out_of_family -->

## Diagnostic checks

1. Expected Ibatt ≈ eclipse load − 1.14 × total panel current.
2. Compare with measured.
3. Balance holds = path works; battery is short of generation (less sun or more load).
4. Measured discharge far above expected = power is not reaching the battery.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-03`.
