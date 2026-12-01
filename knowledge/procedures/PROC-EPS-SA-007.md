# PROC-EPS-SA-007: Characterise a degraded panel

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel's sunlit peak voltage stays well below its siblings' peaks.

<!-- faults: panel_degradation -->

## Diagnostic checks

1. Compute the ratio of the panel's peak to the median sibling peak in the same captures.
2. A ratio near 0.5 suggests one of the two series cells no longer contributes.
3. A ratio between 0.7 and 0.95 suggests partial damage, contamination or extra series resistance.
4. Compare peak current at similar sun angles to see if current is also reduced.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the panel has a measured derating factor.

Escalate if: the ratio keeps falling.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-07`.
