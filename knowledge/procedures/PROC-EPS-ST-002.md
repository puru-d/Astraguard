# PROC-EPS-ST-002: Use the raw hex code to locate a stuck chain

Revision: 1. BIRDS EPS project procedure.

## Applicability

a reading looks frozen.

<!-- faults: stuck_sensor -->

## Diagnostic checks

1. Read the raw code, not the converted value.
2. All ones or all zeros (FF/00) means a disconnected or saturated input.
3. A constant mid-range code points to a stuck multiplexer or stale buffer.
4. Record the code; the same code on two channels suggests a shared failure.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_sensors_telemetry.md`, **Sensor and telemetry procedures**, entry `ST-02`.
