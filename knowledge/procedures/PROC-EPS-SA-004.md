# PROC-EPS-SA-004: Re-plan the power budget for N-1 panels

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel is confirmed as producing no power.

<!-- faults: panel_open_circuit -->

## Diagnostic checks

1. Remove the panel's contribution from the orbit-average generation estimate.
2. Use the remaining four faces' measured sunlit current with the 1.14 energy-balance factor.
3. Compare with the worst-case orbit-average load, including the longest eclipse (about 36 min at 250 mA).
4. If margin is below the mission's minimum, lower duty cycles of non-essential loads (see PB-04).

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: a positive margin is shown for the worst-case orbit.

Escalate if: margin stays negative after shedding non-essential loads.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-04`.
