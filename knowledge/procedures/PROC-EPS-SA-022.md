# PROC-EPS-SA-022: Investigate a panel current gain error

Revision: 1. BIRDS EPS project procedure.

## Applicability

the energy-balance mismatch rises and falls with one panel's output.

<!-- faults: out_of_family, panel_degradation -->

## Diagnostic checks

1. Fit Ibatt against eclipse load minus 1.14 times total panel current.
2. Fit again with that panel's current scaled by a free factor.
3. A factor clearly different from 1 points to a gain error in that panel's current sensor.
4. Use the fitted factor to correct estimates while the sensor is suspect.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: a gain factor is estimated.

Escalate if: the factor drifts between captures.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-22`.
