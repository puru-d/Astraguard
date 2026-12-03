# PROC-EPS-BC-007: Investigate charge current above the limit

Revision: 1. BIRDS EPS project procedure.

## Applicability

charge current beyond what the NiMH pack should accept.

<!-- faults: battery_overcurrent_charge -->

## Diagnostic checks

1. Real overcharge raises voltage and temperature.
2. Check both at the same time.
3. Both normal = suspect the current sensor (ST-15).
4. Both rising = suspect the charge regulator.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-07`.
