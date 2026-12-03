# PROC-EPS-BD-002: Match a spike to the operations schedule

Revision: 1. BIRDS EPS project procedure.

## Applicability

a confirmed spike.

<!-- faults: battery_overcurrent_discharge -->

## Diagnostic checks

1. Pull the schedule for the date: passes, beacons, payload runs, mode changes.
2. A regular pulse train at a fixed interval usually matches a beacon or scheduled transmission.
3. If planned, label it "planned load".
4. If not, go to BD-03.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_discharge.md`, **Battery discharge and voltage procedures**, entry `BD-02`.
