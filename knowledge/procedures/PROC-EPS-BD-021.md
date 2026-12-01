# PROC-EPS-BD-021: Check for brown-out resets after a sag

Revision: 1. BIRDS EPS project procedure.

## Applicability

a deep sag.

<!-- faults: battery_undervoltage, battery_overcurrent_discharge -->

## Diagnostic checks

1. Look for subsystem resets or telemetry gaps right after it.
2. A reset after a sag means too little margin for that load.
3. Limit that load or add a voltage precondition.
4. Record the event.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_discharge.md`, **Battery discharge and voltage procedures**, entry `BD-21`.
