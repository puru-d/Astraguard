# PROC-EPS-SA-023: Handle a panel with noisy output

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel reading jumps sample to sample far more than siblings.

<!-- faults: out_of_family, stuck_sensor -->

## Diagnostic checks

1. Check if noise appears in voltage, current or both.
2. Noise only in one channel points to the measurement chain.
3. Noise in both, correlated, points to a real intermittent contact.
4. Apply a median filter for detection while investigating.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the noise source is classed.

Escalate if: noise grows over captures.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-23`.
