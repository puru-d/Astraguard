# PROC-EPS-BC-006: Check for expected charge termination

Revision: 2. BIRDS EPS project procedure.

## Applicability

charge current near zero in sunlight.

<!-- faults: charge_path_fault -->

## Diagnostic checks

1. Compare the voltage, current, and temperature trends with a normal charge cycle for the same spacecraft.
2. Check the documented charger termination behavior. BIRDS documentation describes negative voltage slope detection for NiMH charging.
3. Treat near-zero charge current as consistent with normal termination only if the available evidence supports it.
4. Keep the alarm open if charger behavior or telemetry quality remains uncertain.

## Allowed actions

Use the steps as operator guidance. Route proposed commands to the operations team for approval.

## Constraints and verification

Apply the checks to the available evidence and record the outcome.

## Provenance

EPS Guard procedure library, written for this project from general small-spacecraft EPS practice and the BIRDS system facts. Not a mission-approved procedure; every commanded step needs operations-team approval.

Source: `proc_battery_charge.md`, **Battery charging procedures**, entry `BC-06`.

Charging reference: https://birdsopensource.github.io/eps-members/eps-faq.html
