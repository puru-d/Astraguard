# PROC-EPS-BC-001: Check a normal charge cycle

Revision: 2. BIRDS EPS project procedure.

## Applicability

routine.

<!-- faults: charge_path_fault, battery_undervoltage -->

## Diagnostic checks

1. Confirm negative battery current during observed charging.
2. Compare voltage and current trends with a healthy charge cycle from the same spacecraft.
3. Check that charge termination is consistent with the spacecraft's documented charger behavior.
4. Compare eclipse discharge and voltage against the same spacecraft's baseline.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-01`.

Charging reference: https://birdsopensource.github.io/eps-members/eps-faq.html
