# PROC-EPS-OE-004: Compare with a predicted eclipse from TLE

Revision: 1. BIRDS EPS project procedure.

## Applicability

eclipse duration in doubt.

<!-- faults: extended_eclipse, no_eclipse_observed -->

## Diagnostic checks

1. Get a TLE for the date.
2. Compute shadow entry and exit.
3. This needs the capture's absolute start time, which the dataset doesn't record.
4. Without it, compare only durations, not timing.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_orbit_eclipse.md`, **Orbit and eclipse procedures**, entry `OE-04`.
