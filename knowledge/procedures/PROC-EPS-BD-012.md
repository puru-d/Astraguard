# PROC-EPS-BD-012: Verify the low-voltage safe-mode threshold

Revision: 1. BIRDS EPS project procedure.

## Applicability

undervoltage seen or trending toward it.

<!-- faults: battery_undervoltage -->

## Diagnostic checks

1. Read the configured threshold.
2. Check it sits below the 3.85 V margin and above the pack's steep end-of-discharge region.
3. Confirm no software update changed it.
4. Change only through the formal procedure.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_discharge.md`, **Battery discharge and voltage procedures**, entry `BD-12`.
