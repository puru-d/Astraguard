# PROC-EPS-OE-013: Use eclipse length in undervoltage diagnosis

Revision: 1. BIRDS EPS project procedure.

## Applicability

low voltage at end of eclipse.

<!-- faults: battery_undervoltage, extended_eclipse -->

## Diagnostic checks

1. Note eclipse length.
2. Longer eclipse = more discharge = lower minimum.
3. Compare minimum voltage with other captures of similar eclipse length.
4. Lower than similar captures = real degradation.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_orbit_eclipse.md`, **Orbit and eclipse procedures**, entry `OE-13`.
