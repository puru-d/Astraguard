# PROC-EPS-BC-014: Check orbit charge balance

Revision: 1. BIRDS EPS project procedure.

## Applicability

whole-orbit energy check.

<!-- faults: charge_path_fault, battery_undervoltage -->

## Diagnostic checks

1. Integrate charge in (sunlight) and charge out (eclipse).
2. In must exceed out by the NiMH charge-efficiency margin.
3. Out > in = battery running down over orbits.
4. Act with PB-04.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-14`.
