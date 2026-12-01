# PROC-EPS-SA-018: Check for a failed EPS input channel

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel reads dark but its face is lit.

<!-- faults: panel_open_circuit -->

## Diagnostic checks

1. Note that each panel enters the EPS board through its own input stage (blocking diode or switch).
2. If the panel temperature is normal and current reads zero, the input stage and the cell string are both candidates.
3. Check whether the EPS reports any input status flags.
4. Review ground test data for that input channel.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the board-side and panel-side causes are both listed.

Escalate if: more than one input on the same board fails.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-18`.
