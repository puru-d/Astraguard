# PROC-EPS-TH-001: Confirm a battery temperature alarm is real

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery temperature outside 0-40 °C.

<!-- faults: battery_cold_charging, battery_over_temperature -->

## Diagnostic checks

1. Mask FF/00 invalid codes (ST-08).
2. Check the reading changes smoothly; batteries heat and cool slowly, so jumps are sensor faults.
3. Compare with panel temperatures and eclipse timing.
4. Proceed only if the reading is plausible.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_thermal.md`, **Thermal procedures**, entry `TH-01`.
