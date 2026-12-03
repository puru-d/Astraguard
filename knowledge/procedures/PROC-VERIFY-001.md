# PROC-VERIFY-001: Post action recovery verification

Revision: 1. Synthetic Aurora-1 procedure.

## Applicability
An approved action has completed

## Diagnostic checks
Monitor all final 30 seconds of a 180-second forecast or execution. Require SOC >=25 percent and generation minus total demand >=-25 W, with the relevant power sensors present.

## Allowed actions
Monitor or escalate; no command.

## Constraints and verification
If criteria fail, report not stabilized and escalate. Distinguish mitigation from mechanical repair. Approval never changes the fault by itself.

## Provenance
Team-authored simulator procedure. NASA reference supports general engineering context only; all command semantics and limits are simulator assumptions.

Background reference: https://www.nasa.gov/smallsat-institute/sst-soa/power-subsystems/
