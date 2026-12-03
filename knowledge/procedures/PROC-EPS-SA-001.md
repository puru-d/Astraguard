# PROC-EPS-SA-001: Confirm a dead panel across captures

Revision: 1. BIRDS EPS project procedure.

## Applicability

one panel voltage stays near the dark level (about 1.25-1.35 V) for a whole sunlit window while other panels reach the 4.5-5.7 V bus.

<!-- faults: panel_open_circuit -->

## Diagnostic checks

1. List every capture of the same satellite after the first alarm.
2. For each, check whether the panel ever rises above 2 V while at least two other faces are lit.
3. Record the first capture where it stopped producing and the last good one.
4. Note whether the change was a step (one capture to the next) or gradual.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the fault is seen in at least two independent captures.

Escalate if: a second panel shows the same pattern.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-01`.
