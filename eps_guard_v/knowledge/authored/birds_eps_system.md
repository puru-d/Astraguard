---
title: BIRDS 1U CubeSat EPS - system facts (project notes)
source: EPS Guard project notes summarising Data in Brief 45 (2022) 108697, doi:10.1016/j.dib.2022.108697 (CC BY 4.0), and this project's own data analysis.
---

# BIRDS CubeSat electrical power system

## Satellites and data
<!-- faults: all -->
The dataset covers four 1U CubeSats built on the Kyushu Institute of Technology BIRDS
standardised bus: NepaliSat-1, Raavana-1 and Uguisu (BIRDS-3) and Tsuru (BIRDS-4). They flew in
a roughly 400 km, 51.6° orbit (about 92.6 minutes per orbit) and rotate freely at about 3 degrees
per second. Each capture is a high-rate recording of about one orbit: every 5 s for the BIRDS-3
satellites and about 10 s for Tsuru. The dataset authors report that two of the BIRDS-3
satellites showed a failure in one of their panels during more than two years of operation.

## Solar panels and sensing
<!-- faults: panel_open_circuit, panel_degradation, stuck_sensor, panel_over_temperature -->
Solar cells are mounted on five faces (+X, +Y, +Z, -X, -Z); the -Y face carries the dipole
antenna. Each panel has two cells in series and the strings are combined in parallel. Panel
current is measured with an LMP8640 current-sense amplifier and each face has a temperature
sensor. In this project's data a dark panel reads about 1.25-1.35 V and a lit panel sits near
the 4.5-5.7 V bus; current readings come in steps of about 4.66 mA.

## Battery and sensing
<!-- faults: battery_overcurrent_discharge, battery_overcurrent_charge, battery_undervoltage, charge_path_fault, battery_cold_charging, battery_over_temperature -->
The battery is six Eneloop NiMH cells (2000 mAh rated each) in a three-series, two-parallel pack,
nominally 3.6 V; the charger limits the pack to 4.2 V. Battery current is measured with an
Allegro ACS722 bidirectional sensor (negative = charging, positive = discharging), battery voltage
with the PIC16F1789 microcontroller's ADC, and battery temperature with a thermistor. A raw
battery-temperature code of FF or 00 is an invalid reading rather than a temperature.

## Healthy behaviour seen in this fleet
<!-- faults: all -->
From the healthy captures analysed in this project: the satellites spend about 30-45 % of an
orbit in eclipse (as little as about 12 % in a high beta-angle season); the battery discharges at
about 250 mA in eclipse; in sunlight battery current follows the energy balance
Ibatt ≈ eclipse load − 1.14 × total panel current; battery voltage stays between about 3.8 and
4.2 V; and panel temperatures range from about −32 °C to about +50 °C.
