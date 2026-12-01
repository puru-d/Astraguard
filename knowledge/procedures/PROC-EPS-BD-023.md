# PROC-EPS-BD-023: Compare discharge across the fleet

Revision: 1. BIRDS EPS project procedure.

## Applicability

an unusual pattern on one satellite.

<!-- faults: battery_overcurrent_discharge, battery_undervoltage -->

## Diagnostic checks

1. Compare eclipse current and minimum voltage with sister satellites in the same period.
2. All share the BIRDS bus, so big differences point at that satellite.
3. Account for different mission operations.
4. Record satellite-specific vs fleet-wide.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_discharge.md`, **Battery discharge and voltage procedures**, entry `BD-23`.
