# PROC-EPS-SA-003: Check the panel current channel of a dead panel

Revision: 1. BIRDS EPS project procedure.

## Applicability

panel voltage reads dark while the face is lit.

<!-- faults: panel_open_circuit, stuck_sensor -->

## Diagnostic checks

1. Read the same panel's current channel over the sunlit window.
2. If it sits at one constant code, compare that value with the eclipse value of the same channel; equal values mean it is the sensor offset and the panel delivers nothing.
3. If current still swings with the spin while voltage reads dark, suspect the voltage-sense path, not the panel.
4. Use the raw hex code, not the converted value, for this comparison.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the power path vs sensor question is answered.

Escalate if: current and voltage disagree for several orbits.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-03`.
