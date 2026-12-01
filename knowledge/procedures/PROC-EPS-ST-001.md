# PROC-EPS-ST-001: Confirm a frozen reading

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel voltage or current stays flat above its dark level in sunlight while other panels swing with the spin.

<!-- faults: stuck_sensor -->

## Diagnostic checks

1. Count consecutive identical raw codes; with 5 s sampling and a ~120 s spin period, more than ~24 identical lit samples cannot be a real signal.
2. Check the same panel's other channels.
3. If they still respond, the panel works and the channel is frozen. Escalate if several channels freeze together.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-01`.
