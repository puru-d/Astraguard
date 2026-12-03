# PROC-EPS-BC-010: Stop charging below 0 °C

Revision: 1. BIRDS EPS project procedure.

## Applicability

charging while battery is below ~0 °C.

<!-- faults: battery_cold_charging -->

## Diagnostic checks

1. Confirm the temperature is valid (not FF/00).
2. Confirm the charge current is real.
3. Check heater status.
4. Follow TH-03 to warm the battery or delay charging.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-10`.
