# PROC-EPS-BD-016: Explain charging seen in eclipse

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery shows charging during eclipse.

<!-- faults: out_of_family, battery_overcurrent_charge -->

## Diagnostic checks

1. Verify the eclipse label (ST-13).
2. If panels are truly dark, charging is impossible; suspect the current sensor.
3. Check the ACS722 sign convention in the decoder.
4. Fix the decoder or mark the sensor.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_discharge.md`, **Battery discharge and voltage procedures**, entry `BD-16`.
