# PROC-EPS-ST-003: Mark a channel unreliable

Revision: 1. BIRDS EPS project procedure.

## Applicability

a channel is confirmed faulty.

<!-- faults: stuck_sensor, out_of_family -->

## Diagnostic checks

1. Add it to the unreliable-channel list with a start date.
2. Stop detectors and the power budget from using it.
3. Replace it with an estimate where possible (e.g. battery current from the energy balance).
4. Keep logging the raw channel in case it recovers.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-03`.
