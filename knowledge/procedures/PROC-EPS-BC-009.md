# PROC-EPS-BC-009: Watch for overcharge heating

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery temperature rising near end of charge.

<!-- faults: battery_overcurrent_charge, battery_over_temperature -->

## Diagnostic checks

1. NiMH turns charge into heat when nearly full.
2. Check if the rise starts as voltage nears 4.2 V.
3. If so, charge termination may be late.
4. Report to the EPS team and watch for over-temperature.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-09`.
