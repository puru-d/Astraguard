# PROC-SA-001: Solar array deployment assessment

Revision: 1. Synthetic Aurora-1 procedure.

## Applicability
Low solar generation in sunlight with deployment under 85 percent and attitude error under 8 degrees

## Diagnostic checks
Confirm valid deployment and attitude sensors. Check generation deficit and battery trend. A persistent deployment reduction with nominal attitude supports a deployment fault.

## Allowed actions
reduce_payload

## Constraints and verification
For this simulator, reduce nonessential payload to 40 W to mitigate power loss. Do not retry deployment: no mechanical redeployment command is supported. Report stabilization rather than repair. Abort if SOC below 25 percent or temperature above 45 C.

## Provenance
Team-authored simulator procedure. NASA reference supports general engineering context only; all command semantics and limits are simulator assumptions.

Background reference: https://www.nasa.gov/smallsat-institute/sst-soa/power-subsystems/
