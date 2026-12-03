# PROC-EPS-SA-010: Rule out shading before declaring degradation

Revision: 1. BIRDS EPS project procedure.

## Applicability

one face is weaker than the others.

<!-- faults: panel_degradation, panel_open_circuit -->

## Diagnostic checks

1. Check which face it is; the -Y face carries the dipole antenna and has no cells, so it is not a panel channel.
2. Consider whether a deployed antenna or structure can shadow part of this face at some spin phases.
3. Shading cuts output only at certain phases; degradation cuts the peak at all phases.
4. Compare peaks over many rotations, not one.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: shading is ruled in or out.

Escalate if: the pattern changed after a deployment event.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-10`.
