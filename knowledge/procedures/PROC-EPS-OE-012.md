# PROC-EPS-OE-012: Distinguish a shadow transition from a fault

Revision: 1. BIRDS EPS project procedure.

## Applicability

an alarm at eclipse entry or exit.

<!-- faults: out_of_family, panel_open_circuit -->

## Diagnostic checks

1. All panels go dark together at entry.
2. One panel dark while others lit is not a transition.
3. Check timing against neighbouring samples.
4. Dismiss transition artefacts (ST-13).

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_orbit_eclipse.md`, **Orbit and eclipse procedures**, entry `OE-12`.
