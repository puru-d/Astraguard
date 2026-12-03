# PROC-EPS-BC-020: Monitor charging with a failed current sensor

Revision: 1. BIRDS EPS project procedure.

## Applicability

battery current frozen in sunlight.

<!-- faults: battery_overcurrent_charge, stuck_sensor, charge_path_fault -->

## Diagnostic checks

1. Use the voltage trend as the charge indicator.
2. Estimate current with the energy balance (ST-04).
3. Disable charge alarms using the frozen channel.
4. Keep voltage-based undervoltage protection active.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-20`.
