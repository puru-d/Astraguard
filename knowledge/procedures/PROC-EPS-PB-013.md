# PROC-EPS-PB-013: Precondition checks before operations

Revision: 1. BIRDS EPS project procedure.

## Applicability

before any high-power operation.

<!-- faults: battery_undervoltage, battery_cold_charging, battery_over_temperature -->

## Diagnostic checks

1. Battery voltage above the operating minimum.
2. Battery temperature in range.
3. Not entering eclipse soon unless budgeted.
4. No open EPS incident affecting the operation.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_power_budget.md`, **Power budget and load procedures**, entry `PB-13`.
