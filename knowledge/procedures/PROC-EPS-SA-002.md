# PROC-EPS-SA-002: Separate an electrical open circuit from an attitude effect

Revision: 1. BIRDS EPS project procedure.

## Applicability

a panel delivers no or little power in sunlight.

<!-- faults: panel_open_circuit, panel_degradation -->

## Diagnostic checks

1. Plot the panel's temperature next to a healthy face.
2. If the temperature still rises and falls with the roughly 2-minute spin period (about 3 deg/s), the face is lit and the missing power is electrical.
3. If the temperature stays flat and cold, the face may be shadowed or pointing away; check spin rate and attitude.
4. Record the conclusion in the incident.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Done when: the cause is classed as electrical or geometric.

Escalate if: temperature is also frozen (possible sensor chain fault, see ST-01).

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_solar_array.md`, **Solar array procedures**, entry `SA-02`.
