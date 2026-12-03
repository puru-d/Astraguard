# PROC-EPS-SA-024: Verify a panel alarm against ground or special-mode data

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel alarm on a capture that may not be normal orbit data.

<!-- faults: panel_open_circuit, panel_degradation, no_eclipse_observed -->

## Diagnostic checks

1. Check whether the capture is marked as ground test or suspect in the processed data.
2. Ground tests under lamps light faces unevenly and are not comparable to orbit.
3. Exclude such captures from failure dating.
4. Re-run the check on orbit captures only.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the alarm is confirmed on orbit data.

Escalate if: it only appears in suspect data (fix the label instead).

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-24`.
