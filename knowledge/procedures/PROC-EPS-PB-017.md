# PROC-EPS-PB-017: Energy balance as a budget check

Revision: 1. BIRDS EPS project procedure.

## Applicability

validating budget numbers.

<!-- faults: charge_path_fault, out_of_family -->

## Diagnostic checks

1. In sunlight Ibatt ≈ eclipse load − 1.14 × total panel current.
2. If this holds, the budget's load estimate is right.
3. If it doesn't, the load or a sensor is off.
4. Correct before planning.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_power_budget.md`, **Power budget and load procedures**, entry `PB-17`.
