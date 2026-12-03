# PROC-EPS-OE-021: Seasonal false alarms

Revision: 1. BIRDS EPS project procedure.

## Applicability

alarms clustering in one season.

<!-- faults: no_eclipse_observed, panel_over_temperature, out_of_family -->

## Diagnostic checks

1. Check whether thresholds were learned in another season.
2. High-beta seasons shift temperatures and eclipse fractions.
3. Use season-aware ranges.
4. Re-run detection.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_orbit_eclipse.md`, **Orbit and eclipse procedures**, entry `OE-21`.
