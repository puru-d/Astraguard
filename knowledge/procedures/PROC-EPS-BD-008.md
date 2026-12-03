# PROC-EPS-BD-008: Classify a low battery voltage

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery voltage below 3.85 V.

<!-- faults: battery_undervoltage -->

## Diagnostic checks

1. Low only during a spike = load sag.
2. No spike, minimum at end of a long eclipse = low state of charge.
3. Minimum eclipse voltage falling over months = capacity fade.
4. Record the class.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_discharge.md`, **Battery discharge and voltage procedures**, entry `BD-08`.
