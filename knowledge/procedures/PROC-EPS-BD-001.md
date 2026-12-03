# PROC-EPS-BD-001: Confirm a discharge spike is real

Revision: 1. BIRDS EPS project procedure.

## Applicability

discharge current well above the ~250 mA eclipse load.

<!-- faults: battery_overcurrent_discharge -->

## Diagnostic checks

1. Check the battery voltage sags at the same time.
2. Check it lasts more than one sample.
3. Check voltage recovers when current falls.
4. No sag and a single sample = glitch (ST-16).

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_discharge.md`, **Battery discharge and voltage procedures**, entry `BD-01`.
