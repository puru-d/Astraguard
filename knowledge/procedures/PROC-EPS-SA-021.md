# PROC-EPS-SA-021: Sanity-check panel voltage scaling

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel's voltage is consistently offset from siblings by a fixed factor.

<!-- faults: panel_degradation, out_of_family -->

## Diagnostic checks

1. Check the dark-level reading: if it also differs by the same factor, the conversion or the divider is off, not the panel.
2. Compare raw codes to converted values.
3. If it is a scaling error, correct the conversion in the decoder rather than flagging degradation.
4. Re-run detection after the fix.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: scaling is confirmed correct.

Escalate if: the offset changes over time.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-21`.
