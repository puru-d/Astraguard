"""Data dictionary: every column of the processed tables, where it comes from and why it exists.

``source``: "raw" = read from the workbook (converted value checked against the raw hex code);
"created" = computed by this project. Used by the app's Data page and as documentation.
"""

from __future__ import annotations

PANEL_FACES = "+Y, +X, −Z, −X, +Z (py, px, mz, mx, pz)"

# group, column, unit, source, how it is made, why we need it
TELEMETRY: list[tuple[str, str, str, str, str, str]] = [
    # ---- identity
    ("Identity", "satellite", "", "created", "Workbook name (NEPALISAT, RAAVANA, UGUISU, TSURU)",
     "Normal ranges are learned per satellite"),
    ("Identity", "mission", "", "created", "BIRDS-3 or BIRDS-4, from the config",
     "BIRDS-3 samples every 5 s, BIRDS-4 every ~10 s"),
    ("Identity", "orbit_id", "", "created", "Satellite + date of the sheet, e.g. TSURU_2021-03-31",
     "One name per recording; splits and results are per recording"),
    ("Identity", "sheet", "", "raw", "Sheet name in the workbook", "Traceability back to the source file"),
    ("Identity", "date", "date", "created", "Parsed from the sheet name (Tsuru sheets assumed 2021)",
     "Orbit context and ordering"),
    ("Identity", "is_ground_test", "yes/no", "created", "True for the two Tsuru 'Test' sheets",
     "Ground tests are excluded from learning and scoring"),
    # ---- time
    ("Time", "sample_idx", "", "raw", "Running sample counter in the sheet", "Order of readings; rebuilding time"),
    ("Time", "t_rel_s", "s", "created", "Seconds since the first reading of the recording",
     "All durations (minimum alarm times, eclipse length) are measured in time, not rows"),
    ("Time", "t_min", "min", "created", "t_rel_s / 60", "Readable time axis for charts and the live clock"),
    ("Time", "sample_period_s", "s", "created", "Median spacing between readings (5 s or ~10 s)",
     "Converts 'N readings' into seconds"),
    ("Time", "t_reconstructed", "yes/no", "created", "True where the clock was broken and time was rebuilt "
     "from the sample counter (734 readings)", "Marks the readings whose time is estimated"),
    # ---- sensors
    ("Sensors (18)", "{face}_voltage_v", "V", "raw", f"Panel voltage, 5 faces: {PANEL_FACES}",
     "Dark ~1.3 V, lit ~4.5–5.7 V: the basis of sunlit/eclipse and dead/weak panel rules"),
    ("Sensors (18)", "{face}_current_ma", "mA", "raw", "Panel current, 5 faces (steps of ~4.66 mA)",
     "Power each face delivers; frozen-sensor and charge checks"),
    ("Sensors (18)", "{face}_temp_c", "°C", "raw", "Panel temperature, 5 faces", "Overheating; normal ranges"),
    ("Sensors (18)", "battery_voltage_v", "V", "raw", "Battery voltage (NiMH 3S2P, max ~4.2 V)",
     "Low-voltage and deep-discharge alarms"),
    ("Sensors (18)", "battery_current_ma", "mA", "raw", "Battery current; negative = charging",
     "Overcurrent spikes, charging in sunlight, load"),
    ("Sensors (18)", "battery_temp_c", "°C", "raw", "Battery temperature", "Over-temperature, cold charging"),
    # ---- quality
    ("Quality", "quality_flag", "category", "created", "Worst problem in the row: ok, missing, sensor_sentinel, "
     "out_of_range, spike", "Bad readings are masked so they can't raise false alarms"),
    ("Quality", "quality_reason", "text", "created", "Which channel had which problem",
     "Explains why a reading was masked"),
    ("Quality", "is_valid", "yes/no", "created", "quality_flag == ok", "Quick filter for clean rows"),
    # ---- sun / shadow
    ("Sun / shadow", "illumination", "sunlit / eclipse", "created", "Sunlit when ≥ 2 panels are above 2 V; flicker "
     "shorter than 3 readings smoothed", "There is no eclipse flag in the data; every threshold depends on it"),
    ("Sun / shadow", "illumination_change", "event", "created", "'eclipse_entry' or 'eclipse_exit' at each "
     "transition", "Eclipse timing and the 60 s transition guard"),
    ("Sun / shadow", "eclipse_segment_id", "number", "created", "1, 2, … for each eclipse in the recording",
     "Measures each eclipse's length (eclipse-too-long rule)"),
    ("Sun / shadow", "min_since_eclipse_entry", "min", "created", "Minutes since the last eclipse started",
     "Context: battery should discharge steadily through an eclipse"),
    ("Sun / shadow", "min_since_eclipse_exit", "min", "created", "Minutes since the last sunrise",
     "Context: charging should start soon after sunrise"),
    ("Sun / shadow", "orbit_phase", "0–1", "created", "Position in the 92.6-min orbit, 0 at the first sunrise",
     "Compares the same point of different orbits (recurring faults)"),
    ("Sun / shadow", "lit_panel_count", "0–5", "created", "Panels delivering more than 20 mA",
     "How many faces see the Sun (the satellite spins)"),
    # ---- power
    ("Power", "{face}_power_mw", "mW", "created", "Panel voltage × current, 5 faces",
     "Power, not voltage alone, shows a weak panel"),
    ("Power", "total_panel_current_ma", "mA", "created", "Sum of the 5 panel currents",
     "Energy balance: what should be charging the battery"),
    ("Power", "total_panel_power_mw", "mW", "created", "Sum of the 5 panel powers", "Supply; dimming detection"),
    ("Power", "battery_power_mw", "mW", "created", "Battery voltage × current", "Energy in/out of the battery"),
    # ---- battery state
    ("Battery state", "battery_mode", "category", "created", "charging (< −10 mA), discharging (> 10 mA), idle, "
     "unknown", "Readable state; checks that the battery charges in sunlight"),
    ("Battery state", "battery_net_charge_mah", "mAh", "created", "Running total of charge in (+) / out (−) since "
     "the start", "Whether an orbit ends with the battery fuller or emptier"),
    ("Battery state", "battery_net_energy_mwh", "mWh", "created", "Running total of energy in/out",
     "Same, in energy"),
    ("Battery state", "dvbat_dt_v_per_min", "V/min", "created", "Change of battery voltage per minute",
     "A fast drop shows a sudden load or a failing cell"),
    ("Battery state", "dtbatt_dt_c_per_min", "°C/min", "created", "Change of battery temperature per minute",
     "Heater stuck on or thermal runaway shows as a steady rise"),
]

# one row per recording
ORBITS: list[tuple[str, str, str]] = [
    ("orbit_id, satellite, mission, date, sheet, is_ground_test", "Identity", "Which recording this is"),
    ("n_samples, sample_period_s, duration_min", "Size", "How long the recording is (most are ~1 orbit)"),
    ("eclipse_frac, eclipse_min, n_eclipse_entries, n_eclipse_exits, longest_eclipse_segment_min", "Eclipse",
     "Shadow share and length; spots recordings with no or too-long eclipses"),
    ("vbat_min, vbat_max, ibatt_min_ma, ibatt_max_ma, tbatt_min_c, tbatt_max_c", "Battery ranges",
     "Quick health view of each recording"),
    ("charging_frac, net_charge_mah", "Energy", "Did the battery charge enough over the orbit?"),
    ("pct_valid, n_missing, n_sensor_sentinel, n_out_of_range, n_spike", "Data quality",
     "How much of the recording was usable"),
    ("known_faults, suspect_reason", "Labels", "Real faults (+Y panel on Raavana, Uguisu) and recordings with an "
     "unclear operating mode; both are kept out of 'normal'"),
    ("n_source_rows, n_empty_rows_dropped, n_values_blanked, n_ts_reconstructed", "Processing log",
     "What cleaning changed in this recording"),
]


def telemetry_table():
    import pandas as pd

    return pd.DataFrame(TELEMETRY, columns=["group", "column", "unit", "source", "how it is made", "why we need it"])


def orbits_table():
    import pandas as pd

    return pd.DataFrame(ORBITS, columns=["columns", "group", "why we need it"])
