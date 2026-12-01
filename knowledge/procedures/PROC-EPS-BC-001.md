# PROC-EPS-BC-001: Check a normal charge cycle

Revision: 1. BIRDS EPS project procedure.

## Applicability

routine.

<!-- faults: charge_path_fault, battery_undervoltage -->

## Diagnostic checks

1. In sunlight battery current is negative (charging, ACS722 convention).
2. Voltage rises toward the 4.2 V limit.
3. Current tapers near the limit.
4. In eclipse current is ~+250 mA and voltage falls slowly.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-01`.
