# PROC-EPS-BC-016: Charging changed after a mode change or upload

Revision: 1. BIRDS EPS project procedure.

## Applicability

charging behaviour changed right after a mode change or software upload.

<!-- faults: charge_path_fault -->

## Diagnostic checks

1. List configuration changes.
2. Check charge-related parameters (limits, enables).
3. Compare before and after.
4. Propose reverting the parameter if it caused the change.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-16`.
