# PROC-EPS-BC-023: Verify charging after any EPS action

Revision: 1. BIRDS EPS project procedure.

## Applicability

any reset, power cycle or parameter change touching the EPS.

<!-- faults: charge_path_fault, battery_overcurrent_charge -->

## Diagnostic checks

1. Watch the next two sunlit periods.
2. Confirm negative battery current and rising voltage.
3. Confirm taper near 4.2 V.
4. Confirm normal temperatures.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-23`.
