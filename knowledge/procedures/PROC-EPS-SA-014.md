# PROC-EPS-SA-014: Account for efficiency loss at high panel temperature

Revision: 1. BIRDS EPS project procedure.

## Applicability

panels running hotter than usual for several captures.

<!-- faults: panel_over_temperature, panel_degradation -->

## Diagnostic checks

1. Note that silicon and multi-junction cell voltage falls as temperature rises.
2. Compare the sunlit peak voltage in hot captures with cooler ones of the same satellite.
3. Do not mistake temperature-driven voltage loss for degradation; normalise by temperature before trending.
4. Lower generation estimates for hot seasons.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the budget uses season-appropriate generation.

Escalate if: voltage stays low after temperatures return to normal.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-14`.
