# PROC-LOAD-001: Payload overload load shedding

Revision: 1. Synthetic Aurora-1 procedure.

## Applicability
Payload demand above 850 W and negative power balance with otherwise nominal attitude and deployment

## Diagnostic checks
Compare total demand (300 W base + payload) with solar generation. Query attitude and deployment to distinguish excess demand from generation loss.

## Allowed actions
reduce_payload

## Constraints and verification
Only nonessential payload can be reduced, to 40 W in this simulator. Preserve the fixed 300 W base load. Require valid payload, SOC and temperature measurements; SOC >=25 percent, temperature <=45 C. Preview must stabilize power before approval.

## Provenance
Team-authored simulator procedure. NASA reference supports general engineering context only; all command semantics and limits are simulator assumptions.

Background reference: https://www.nasa.gov/smallsat-institute/sst-soa/power-subsystems/
