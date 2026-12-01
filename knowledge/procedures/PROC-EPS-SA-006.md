# PROC-EPS-SA-006: Look for intermittent open circuits

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel drops to dark level for part of a lit window then comes back.

<!-- faults: panel_open_circuit, panel_degradation -->

## Diagnostic checks

1. Mark each dropout with its start and end time and the panel temperature at that moment.
2. Check whether dropouts happen at hot or cold extremes (a cracked solder joint opens on thermal expansion).
3. Check whether they repeat at the same spin phase (a connector moving under load is unlikely in free spin, so phase repetition points to shading).
4. Count dropouts per capture over time.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: dropouts are correlated with temperature or not.

Escalate if: dropout rate is increasing.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-06`.
