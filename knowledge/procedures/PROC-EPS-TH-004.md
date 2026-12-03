# PROC-EPS-TH-004: Check a heater that never turns on

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery repeatedly below 0 °C with no extra heater current.

<!-- faults: battery_cold_charging -->

## Diagnostic checks

1. Compare eclipse discharge current in cold vs warm orbits; a working heater adds a step load.
2. No step = heater off, disabled or failed.
3. Check heater enable configuration.
4. Report to EPS and thermal teams.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_thermal.md`, **Thermal procedures**, entry `TH-04`.
