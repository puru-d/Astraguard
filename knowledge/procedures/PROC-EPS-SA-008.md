# PROC-EPS-SA-008: Derate a degraded panel in the power budget

Revision: 1. BIRDS EPS project procedure.

## Applicability

a derating factor has been measured (SA-07).

<!-- faults: panel_degradation -->

## Diagnostic checks

1. Multiply the panel's nominal contribution by its measured power ratio (voltage ratio times current ratio).
2. Recompute orbit-average generation and margin.
3. Store the derating value with the date so later trends compare against it.
4. Tell mission planning which operations lose margin.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the budget uses measured, not nominal, output.

Escalate if: margin falls below the minimum.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-08`.
