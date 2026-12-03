# PROC-ATT-001: Safe sun pointing correction

Revision: 1. Synthetic Aurora-1 procedure.

## Applicability
Low generation in sunlight, sun angle above 20 degrees, deployment at least 85 percent, valid attitude data

## Diagnostic checks
Confirm that the array is deployed and the attitude signal is valid. Compare angle trend with generation. Preview a sun pointing correction before requesting operator approval.

## Allowed actions
safe_sun_pointing

## Constraints and verification
Only in sunlight with SOC >=25 percent and temperature <=45 C. The simulator exponentially returns angle toward 2 degrees with a 12-second time constant. Do not execute with missing attitude or deployment evidence. Abort if preview fails stabilization.

## Provenance
Team-authored simulator procedure. NASA reference supports general engineering context only; all command semantics and limits are simulator assumptions.

Background reference: https://www.nasa.gov/smallsat-institute/sst-soa/guidance-navigation-and-control/
