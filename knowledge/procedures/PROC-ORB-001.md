# PROC-ORB-001: Normal eclipse verification

Revision: 1. Synthetic Aurora-1 procedure.

## Applicability
Reported eclipse and reduced solar power

## Diagnostic checks
Confirm eclipse context and battery state. In an expected eclipse, low generation alone is nominal; monitor SOC and reassess after sunlight returns.

## Allowed actions
Monitor or escalate; no command.

## Constraints and verification
Escalate if SOC below 25 percent or eclipse duration exceeds the declared scenario duration. Never command sun pointing merely to compensate for absence of illumination.

## Provenance
Team-authored simulator procedure. NASA reference supports general engineering context only; all command semantics and limits are simulator assumptions.

Background reference: https://www.nasa.gov/smallsat-institute/sst-soa/power-subsystems/
