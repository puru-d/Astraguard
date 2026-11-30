from datetime import date

import numpy as np
import pandas as pd
import pytest

from eps_guard.loader import _map_columns, load_sheet, normalize_raw, parse_sheet_date
from eps_guard.schema import CHANNELS, channel_label


@pytest.mark.parametrize(
    "name, year, expected",
    [
        ("9 Nov 2020", None, date(2020, 11, 9)),
        ("10 April 2021", None, date(2021, 4, 10)),
        ("23 October 2020", None, date(2020, 10, 23)),
        ("March 28", 2021, date(2021, 3, 28)),
        ("September 07", 2021, date(2021, 9, 7)),
        ("January 02 2022", 2021, date(2022, 1, 2)),
        ("Test1 w batt", 2021, None),
    ],
)
def test_parse_sheet_date(name, year, expected):
    assert parse_sheet_date(name, year) == expected


def test_normalize_raw_keeps_hex_digits():
    assert normalize_raw(10, 4) == "0010"  # Excel turned '0010' into int 10
    assert normalize_raw("bd", 2) == "BD"
    assert normalize_raw(np.nan, 2) is None
    assert normalize_raw("  ", 2) is None


def test_header_variants_map_to_canonical():
    cols = ["Time stamp", "Tpy (raw)", "Tpy (°C)", "Vmz (mV)", "Ibatt(raw)", "Ibatt(mA)", "Tbatt raw)", "Tbatt (℃)"]
    time_col, mapping = _map_columns(cols)
    assert time_col == "Time stamp"
    assert mapping["Tpy (°C)"][:2] == ("py_temp_c", "eng")
    assert mapping["Vmz (mV)"][:3] == ("mz_voltage_v", "eng", 1e-3)
    assert mapping["Tbatt raw)"][:2] == ("battery_temp_c", "raw")
    assert mapping["Ibatt(mA)"][:2] == ("battery_current_ma", "eng")


def test_channel_label():
    assert channel_label("mz_voltage_v") == "-Z voltage (V)"
    assert channel_label("battery_temp_c") == "Battery temp (°C)"


def _source_sheet(n=4):
    """Minimal sheet in the source layout (raw + engineering column per channel)."""
    data = {"Time Stamp": [0.0, 5.0, np.nan, np.nan][:n]}
    keys = ["Tpy", "Tpx", "Tmz", "Tmx", "Tpz", "Vpy", "Vpx", "Vmz", "Vmx", "Vpz",
            "Ipy", "Ipx", "Imz", "Imx", "Ipz", "Vbat", "Ibatt", "Tbatt"]
    for k in keys:
        data[f"{k} (raw)"] = ["0A"] * n
        data[f"{k} (x)"] = [1000.0] * n
    return pd.DataFrame(data)


def test_load_sheet_blanks_values_without_raw_and_rebuilds_time():
    src = _source_sheet()
    src.loc[1, "Vbat (raw)"] = np.nan  # value never received -> engineering 0.0 is fake
    src.loc[1, "Vbat (x)"] = 0.0
    frame, stats = load_sheet(src, satellite="SAT", mission="M", sheet="1 Jan 2021",
                              sheet_date=date(2021, 1, 1), is_ground_test=False)
    assert np.isnan(frame.loc[1, "battery_voltage_v"])
    assert stats["n_values_blanked"] == 1
    assert frame["t_rel_s"].tolist() == [0.0, 5.0, 10.0, 15.0]
    assert frame["t_reconstructed"].tolist() == [False, False, True, True]
    assert frame.loc[0, "py_voltage_v"] == pytest.approx(1.0)  # mV -> V
    assert set(CHANNELS) <= set(frame.columns)
    assert frame["orbit_id"].iat[0] == "SAT_2021-01-01"


def test_load_sheet_drops_fully_empty_rows():
    src = _source_sheet()
    for c in src.columns[1:]:
        src.loc[3, c] = np.nan if "raw" in c else 0.0
    frame, stats = load_sheet(src, satellite="SAT", mission="M", sheet="s",
                              sheet_date=date(2021, 1, 1), is_ground_test=False)
    assert len(frame) == 3
    assert stats["n_empty_rows_dropped"] == 1
