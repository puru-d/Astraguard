# PROC-EPS-SA-019: Record a panel failure in the fleet history

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel fault is confirmed.

<!-- faults: panel_open_circuit, panel_degradation -->

## Diagnostic checks

1. Note the satellite, face, first bad capture, last good capture and failure type.
2. Attach the evidence plots.
3. Add the fault to the known-faults list in the project config so later detection treats it as known.
4. Share with other satellites' teams in the same bus family.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the entry exists in the known-faults list.

Escalate if: the same face fails on another satellite.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-19`.
