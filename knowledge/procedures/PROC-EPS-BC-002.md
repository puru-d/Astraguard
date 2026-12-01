# PROC-EPS-BC-002: Confirm the battery is not charging

Revision: 2. BIRDS EPS project procedure.

## Applicability

panels produce current but the battery discharges for minutes.

<!-- faults: charge_path_fault -->

## Diagnostic checks

1. Confirm at least two panels lit.
2. Confirm battery current positive for several minutes.
3. Check for expected charge termination against the spacecraft's documented charger behavior and recent voltage, current, and temperature trends.
4. Compare expected and measured battery current using the same spacecraft's load and generation baseline. Treat a charge-path fault as a candidate if the mismatch persists after checking sensor validity and increased loads.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-02`.

Charging reference: https://birdsopensource.github.io/eps-members/eps-faq.html
