# PROC-BAT-002: Battery degradation evidence and escalation

Revision: 1. Synthetic Aurora-1 procedure.

## Applicability
Unexpectedly fast battery discharge during a sustained power deficit

## Diagnostic checks
Use 61 consecutive 1 Hz observations spanning 60 seconds. Every solar power, payload power and battery SOC reading must be present and valid. Compare observed SOC loss with expected loss: sum(300 W + payload W - solar W) * 100 / (1500 Wh * 3600). Nominal capacity 1500 Wh is a declared simulator assumption. Require positive deficit throughout, expected loss >=0.1 percentage points and no SOC clipping. A discharge ratio >=1.5 supports battery_degradation; ratio below 0.5 is inconsistent evidence. Missing or insufficient evidence requires unknown and escalation. Low SOC alone never establishes degradation.

## Allowed actions
Monitor or escalate; no command.

## Constraints and verification
Always escalate battery_degradation without commands. No payload reduction, pointing command, repair or recovery claim is permitted. Healthy eclipse discharge consistent with nominal capacity is monitoring, not degradation. These thresholds are team-defined simulation assumptions, not flight limits.

## Provenance
Team-authored simulator procedure. NASA reference supports general engineering context only; all command semantics and limits are simulator assumptions.

Background reference: https://www.nasa.gov/smallsat-institute/sst-soa/power-subsystems/
