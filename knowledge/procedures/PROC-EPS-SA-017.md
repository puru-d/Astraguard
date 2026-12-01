# PROC-EPS-SA-017: Respond to two panels failing

Revision: 1. BIRDS EPS project procedure.

## Applicability

a second panel stops producing.

<!-- faults: panel_open_circuit, battery_undervoltage -->

## Diagnostic checks

1. Recompute generation for N-2 panels immediately.
2. Check minimum battery voltage in recent eclipses against the 3.85 V margin.
3. Prepare a reduced-operations plan with payload and transmitter duty cycles lowered.
4. Consider whether a common cause (EPS input stage, shared harness) could take out more panels.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: a reduced-operations plan is approved.

Escalate if: the power budget is negative for the worst orbit.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-17`.
