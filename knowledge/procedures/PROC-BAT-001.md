# PROC-BAT-001: Battery protection and escalation

Revision: 1. Synthetic Aurora-1 procedure.

## Applicability
Low battery SOC or continuing discharge

## Diagnostic checks
Check SOC trend, power balance and sensor validity. A low SOC is a symptom, not proof of battery failure. This version has no battery-fault diagnosis.

## Allowed actions
Monitor or escalate; no command.

## Constraints and verification
SOC below 25 percent blocks automated recovery recommendations in this prototype and requires operator escalation. Limits are simulator policy, not NASA flight limits.

## Provenance
Team-authored simulator procedure. NASA reference supports general engineering context only; all command semantics and limits are simulator assumptions.

Background reference: https://www.nasa.gov/smallsat-institute/sst-soa/power-subsystems/
