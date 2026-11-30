---
title: EPS fault-handling handbook (project notes)
source: EPS Guard project notes, written for this project from general small-spacecraft EPS practice. Not an external standard; verify against the mission's own procedures.
---

# EPS fault-handling handbook
<!-- faults: all -->

General guidance for diagnosing and responding to electrical power system (EPS) faults on
small satellites such as 1U CubeSats. Every recovery action on a real spacecraft must follow
the mission's approved procedures and be reviewed by the operations team before it is
commanded. Prefer reversible, low-risk actions first, and confirm each step with telemetry
before the next one.

## Solar panel produces no power
<!-- faults: panel_open_circuit -->
A panel whose voltage stays near zero for a whole sunlit period, while the other faces reach
the bus voltage, is not delivering power. Typical causes on body-mounted CubeSat panels are an
open circuit in the cell string (cracked interconnect, failed solder joint after thermal
cycling), a broken harness or connector between the panel and the EPS board, or a failed input
stage (blocking diode, input switch) on the EPS board.

The key discriminator between an electrical fault and an attitude effect is temperature: if the
panel's temperature still rises and falls with illumination like the other faces, the face is
being lit and the missing power is electrical. If its current channel also reads a constant
value, that value is most likely the sensor offset and the panel delivers nothing.

Response: confirm that the condition persists across several orbits; remove the panel from the
power budget (plan for N-1 panels); review whether the remaining generation still covers the
worst-case orbit-average load with margin; reduce duty cycles of non-essential loads if not.
A hardware open circuit cannot normally be repaired in orbit, so the goal is to operate safely
with reduced generation and to track whether other panels show early signs of the same failure.

## Solar panel output degraded
<!-- faults: panel_degradation -->
A panel that still produces some output but whose peak voltage stays well below its siblings'
has lost part of its string. When panel cells are wired two in series, losing one cell roughly
halves the panel's open-circuit voltage, so a peak near half of the bus voltage is a strong hint
that one series cell no longer contributes. Other causes are cracked or partially shorted cells,
coverglass or contamination damage, and increased series resistance in the harness.

Response: derate the panel in the power budget using its measured output, trend its sunlit peak
voltage over time to distinguish a sudden step (cell or interconnect failure) from a slow
decline (radiation or contamination), and keep monitoring for progression to an open circuit.

## Frozen or stuck telemetry reading
<!-- faults: stuck_sensor -->
A reading that stays flat while the satellite spins and the other faces' readings swing usually
points at the measurement chain rather than the panel: a frozen ADC channel, a stuck analogue
multiplexer input, loss of supply to a current-sense amplifier, or software that keeps reporting
a stale value. If the same panel's other quantity (voltage vs current) still responds, the panel
itself is working. A raw telemetry code that never changes supports a frozen acquisition chain.

Response: flag the channel as unreliable so detectors and the power budget do not rely on it;
check whether a subsystem reset or a power cycle of the sensor supply is permitted; compare with
redundant measurements (sum of panel currents vs battery current) to keep estimating the quantity.

## Battery discharge current spikes
<!-- faults: battery_overcurrent_discharge, battery_undervoltage -->
Discharge current far above the normal load, together with a short battery-voltage sag that
recovers afterwards, means the battery really supplied a large transient load. A regular train
of pulses at a fixed interval, or spikes that occur at the same point of the orbit in several
captures, is typical of a scheduled high-power operation such as a radio transmission or payload
activity. Irregular, unplanned spikes can indicate a latch-up (a single-event effect that makes a
device draw excess current until it is power-cycled) or a developing short.

Response: correlate the timing with the operations schedule first. If the load was planned,
check that the depth of discharge it causes, especially in eclipse, stays within the battery's
safe limits and avoid stacking high-power operations in eclipse. If it was not planned and it
persists, power-cycle the suspected subsystem according to procedure and watch whether the
current returns to normal; repeated unexplained spikes warrant investigating a hardware short.

## Battery voltage low
<!-- faults: battery_undervoltage -->
A low battery voltage during a current spike is a load sag; a low voltage without a spike points
to a low state of charge, a deep discharge through a long eclipse, or capacity fade of the cells.
For a three-cell NiMH pack the voltage falls steeply near the end of discharge, so a sinking
minimum eclipse voltage over many orbits is an early warning of reduced capacity.

Response: reduce eclipse loads, check that the low-voltage safe-mode threshold is configured
correctly, and trend the minimum eclipse voltage across captures.

## Battery not charging in sunlight
<!-- faults: charge_path_fault -->
If the panels produce current but the battery keeps discharging for minutes, the power is not
reaching the battery. Causes include a failed charge regulator or power-path switch, a load that
exceeds generation, or a battery current sensor fault. A battery that sits at its maximum charge
voltage legitimately stops accepting current, so check the state of charge first. An energy
balance (battery current expected from panel supply and load) separates a broken charge path
from reduced sunlight, because with reduced sunlight the balance still holds.

Response: shed non-essential loads, verify the charge regulator status, and consider safe mode if
the battery keeps losing charge across orbits.

## Solar panel over-temperature
<!-- faults: panel_over_temperature -->
A panel hotter than the fleet's usual range is usually a face kept in the Sun for longer than
usual, for example because the spin slowed or the attitude changed, or because of a high beta
angle season with short or no eclipses. If one face is far hotter than every other face while it
was lit less than half the time, sunlight alone does not explain it: suspect localised heating
(a fault dissipating power on that face) or a faulty thermistor reading.

Response: check spin rate and attitude, compare with the eclipse fraction, cross-check the
thermistor against neighbouring readings, and account for reduced cell efficiency at high
temperature in the power budget.

## Battery temperature limits
<!-- faults: battery_cold_charging, battery_over_temperature -->
Nickel-metal hydride cells should be charged only above about 0 °C; charging colder reduces
charge acceptance and can damage the cells. High temperatures accelerate ageing and can result
from overcharge, high discharge current, or a heater stuck on. Response: control charging with
the battery heater or by delaying charge when cold; reduce charge or load current when hot.

## Generic out-of-range reading
<!-- faults: out_of_family -->
A reading outside the range learned from healthy data, with no more specific diagnosis, is an
early indicator rather than a conclusion. Look at related channels at the same time, check for
sensor calibration drift (gain or offset error) by comparing redundant measurements such as the
sum of panel currents against the battery current, and add a specific rule if the pattern recurs.
A current-sensor gain error makes one panel's reported current scale with its true current, so
the energy-balance mismatch rises and falls with that panel's output.
