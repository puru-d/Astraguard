# PROC-EPS-ST-001: Confirm a frozen reading

Revision: 2. BIRDS EPS project procedure.

## Applicability

a panel voltage or current stays flat above its dark level in sunlight while other panels swing with the spin.

<!-- faults: stuck_sensor -->

## Diagnostic checks

1. Measure the duration of the flat run using recording timestamps and exclude gaps. Compare it with the observed cycle on healthy faces. Use raw codes when available and treat repeated readings as evidence of a possible freeze.
2. Check the same panel's other channels.
3. If they still respond, a frozen channel is more likely. Escalate if several channels freeze together.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-01`.

Sampling reference: https://github.com/BIRDSOpenSource/EPS_dataset
