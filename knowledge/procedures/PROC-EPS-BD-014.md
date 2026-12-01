# PROC-EPS-BD-014: Handle a voltage step without a load

Revision: 1. BIRDS EPS project procedure.

## Applicability

voltage drops and stays, current unchanged.

<!-- faults: battery_undervoltage, out_of_family -->

## Diagnostic checks

1. Run the ADC drift check (ST-09).
2. A drop near one NiMH cell (~1.2 V) suggests a shorted cell.
3. A small step is more likely measurement.
4. Report a cell-sized drop immediately.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_discharge.md`, **Battery discharge and voltage procedures**, entry `BD-14`.
