---
title: Eclipses, beta angle and EPS behaviour (project notes)
source: EPS Guard project notes on orbital geometry, written for this project. Eclipse dates are well-known astronomical events; verify against a published eclipse catalogue.
---

# Eclipses, beta angle and EPS behaviour

## Earth-shadow eclipses every orbit
<!-- faults: extended_eclipse, no_eclipse_observed, battery_undervoltage, all -->
In low Earth orbit the satellite passes through Earth's shadow once per orbit. At about 400 km
the longest possible eclipse is roughly 36 minutes. How long the eclipse lasts depends on the
beta angle, the angle between the orbit plane and the Sun direction: near beta zero the eclipse
is longest, and above a critical beta angle (about 70° at this altitude) there is no eclipse at
all for a few days. For a 51.6° orbit the beta angle cycles over weeks, so short or absent
eclipses are a normal seasonal effect, not a fault. Panels reading dark for much longer than the
longest possible eclipse means the darkness is not an eclipse: suspect a generation or sensing
failure.

## Solar eclipses caused by the Moon
<!-- faults: extended_eclipse, charge_path_fault, out_of_family -->
During a solar eclipse, a satellite that passes through the Moon's penumbra sees the Sun partly
covered for a few minutes. All lit panels lose output together and by the same fraction, and the
battery charges less or briefly discharges. Because every panel dims at once and the energy
balance still holds, this is distinguishable from a single-panel fault or a broken charge path.
Solar eclipses in the period of this dataset: 21 June 2020 (annular), 14 December 2020 (total),
10 June 2021 (annular), 4 December 2021 (total).

## Lunar eclipses do not affect the EPS
<!-- faults: all -->
A lunar eclipse is the Moon passing through Earth's shadow. It does not change the sunlight that
reaches a satellite, so it has no effect on solar generation or battery behaviour and is not a
cause of EPS anomalies. Lunar eclipses in the dataset period: 10 January, 5 June, 5 July and
30 November 2020 (penumbral), 26 May 2021 (total), 19 November 2021 (partial).

## Using orbit context in a diagnosis
<!-- faults: all -->
Compare a capture's measured eclipse fraction with the fleet's usual range and with the season.
An eclipse fraction far below normal makes over-temperature more likely and is legitimate at high
beta angle; an eclipse far longer than physically possible is a fault indicator. For an exact
check, compute the satellite's shadow entry and exit from a two-line element set (TLE) for the
date; this needs the capture's absolute start time, which the dataset does not record.
