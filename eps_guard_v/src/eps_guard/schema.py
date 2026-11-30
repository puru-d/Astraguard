"""Canonical channel names and metadata for BIRDS EPS telemetry."""

from __future__ import annotations

# Panel key in source headers -> human-readable face name. There is no -Y solar panel
# (the -Y face carries the dipole antenna).
PANELS: dict[str, str] = {"py": "+Y", "px": "+X", "mz": "-Z", "mx": "-X", "pz": "+Z"}

# Source quantity letter -> (canonical suffix, scale applied to source engineering value)
_PANEL_QTY = {
    "T": ("temp_c", 1.0),
    "V": ("voltage_v", 1e-3),  # source is mV
    "I": ("current_ma", 1.0),
}

BATTERY_CHANNELS = {
    "Vbat": "battery_voltage_v",
    "Ibatt": "battery_current_ma",
    "Tbatt": "battery_temp_c",
}

# Raw hex width (digits) per source key, from the dataset paper (Table 1).
_RAW_WIDTH = {"T": 4, "V": 4, "I": 2, "Vbat": 2, "Ibatt": 4, "Tbatt": 2}


def source_key_to_channel(key: str) -> tuple[str, float, int]:
    """Map a source key like 'Tpy' or 'Ibatt' to (canonical name, scale, raw hex width)."""
    if key in BATTERY_CHANNELS:
        return BATTERY_CHANNELS[key], 1.0, _RAW_WIDTH[key]
    qty, panel = key[0].upper(), key[1:].lower()
    if qty not in _PANEL_QTY or panel not in PANELS:
        raise KeyError(f"unknown telemetry key: {key!r}")
    suffix, scale = _PANEL_QTY[qty]
    return f"{panel}_{suffix}", scale, _RAW_WIDTH[qty]


def panel_cols(suffix: str) -> list[str]:
    """e.g. panel_cols('voltage_v') -> ['py_voltage_v', 'px_voltage_v', ...]"""
    return [f"{p}_{suffix}" for p in PANELS]


PANEL_TEMP = panel_cols("temp_c")
PANEL_VOLTAGE = panel_cols("voltage_v")
PANEL_CURRENT = panel_cols("current_ma")
BATTERY = list(BATTERY_CHANNELS.values())

# All engineering channels in display order.
CHANNELS: list[str] = PANEL_TEMP + PANEL_VOLTAGE + PANEL_CURRENT + BATTERY

_UNIT_LABEL = {"c": "°C", "v": "V", "ma": "mA"}
CHANNEL_UNITS = {c: _UNIT_LABEL[c.rsplit("_", 1)[1]] for c in CHANNELS}


def channel_label(channel: str) -> str:
    """'py_voltage_v' -> '+Y voltage (V)'; 'battery_temp_c' -> 'Battery temp (°C)'."""
    head, unit = channel.rsplit("_", 1)
    who, qty = head.split("_", 1)
    who = PANELS.get(who, who.capitalize())
    return f"{who} {qty} ({CHANNEL_UNITS[channel]})"


def limit_group(channel: str) -> str:
    """Group name used for quality limits: panel_voltage_v, battery_temp_c, ..."""
    if channel in BATTERY:
        return channel
    return "panel_" + channel.split("_", 1)[1]
