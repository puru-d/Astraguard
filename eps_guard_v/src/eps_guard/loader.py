"""Read the BIRDS EPS workbooks into one tidy table.

Each workbook holds one satellite; each sheet holds one high-rate capture of about one
orbit. Every channel appears twice: a raw hex column and an engineering-unit column.

Rules applied here (no judgement calls, just undoing spreadsheet artefacts):
  * Headers are mapped to canonical names (see ``schema``); typos such as
    ``Tbatt raw)`` are tolerated.
  * The raw hex value is the source of truth. A blank raw cell means the value was
    never received, so the engineering value (which the spreadsheet shows as 0.0)
    becomes NaN.
  * Rows with no data at all are dropped and counted.
  * Missing timestamps (usually at the end of a sheet) are rebuilt from the median
    sample period and marked in ``t_reconstructed``.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .config import Config
from .schema import CHANNELS, source_key_to_channel

_KEY_RE = re.compile(r"^\s*(Vbat|Ibatt|Tbatt|[TVI][pm][xyz])", re.IGNORECASE)
_DATE_FORMATS = ("%d %b %Y", "%d %B %Y", "%B %d %Y", "%b %d %Y")


def parse_sheet_date(name: str, default_year: int | None = None) -> date | None:
    """Parse sheet names like '9 Nov 2020', '10 April 2021', 'March 28', 'January 02 2022'."""
    text = " ".join(name.split())
    candidates = [text]
    if default_year is not None and not re.search(r"\b\d{4}\b", text):
        candidates.append(f"{text} {default_year}")
    for cand in candidates:
        for fmt in _DATE_FORMATS:
            try:
                return datetime.strptime(cand, fmt).date()
            except ValueError:
                continue
    return None


def normalize_raw(value: object, width: int) -> str | None:
    """Return the raw hex code as an upper-case, zero-padded string, or None if blank.

    Excel turns all-digit hex codes such as '0010' into the integer 10, so integers
    are read back as their digit string ('0010'), not converted from decimal.
    """
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    if isinstance(value, (int, np.integer)):
        text = str(int(value))
    elif isinstance(value, (float, np.floating)):
        text = str(int(value)) if float(value).is_integer() else str(value)
    else:
        text = str(value).strip()
    if not text:
        return None
    return text.upper().zfill(width)


def _map_columns(columns: list[str]) -> tuple[str, dict[str, tuple[str, str, float, int]]]:
    """Return (time column, {source column: (canonical, 'raw'|'eng', scale, width)})."""
    time_col = columns[0]
    mapping: dict[str, tuple[str, str, float, int]] = {}
    for col in columns[1:]:
        m = _KEY_RE.match(str(col))
        if not m:
            continue
        key = m.group(1)
        key = key if key in ("Vbat", "Ibatt", "Tbatt") else key[0].upper() + key[1:].lower()
        canonical, scale, width = source_key_to_channel(key)
        kind = "raw" if "raw" in str(col).lower() else "eng"
        mapping[col] = (canonical, kind, scale, width)
    return time_col, mapping


def load_sheet(
    df: pd.DataFrame,
    *,
    satellite: str,
    mission: str,
    sheet: str,
    sheet_date: date | None,
    is_ground_test: bool,
) -> tuple[pd.DataFrame, dict]:
    """Convert one source sheet into canonical form. Returns (frame, load stats)."""
    time_col, mapping = _map_columns(list(df.columns))

    out = pd.DataFrame(index=df.index)
    raw = pd.DataFrame(index=df.index)
    for col, (canonical, kind, scale, width) in mapping.items():
        if kind == "eng":
            out[canonical] = pd.to_numeric(df[col], errors="coerce") * scale
        else:
            raw[f"raw_{canonical}"] = [normalize_raw(v, width) for v in df[col]]

    missing_channels = [c for c in CHANNELS if c not in out.columns]
    if missing_channels:
        raise ValueError(f"{satellite}/{sheet}: missing channels {missing_channels}")

    # Raw hex is the source of truth: blank raw -> value never received.
    blanked = 0
    for c in CHANNELS:
        rc = f"raw_{c}"
        if rc in raw.columns:
            mask = raw[rc].isna() & out[c].notna()
            blanked += int(mask.sum())
            out.loc[mask, c] = np.nan

    # Drop rows that carry no information at all.
    empty = out[CHANNELS].isna().all(axis=1)
    out, raw = out[~empty], raw[~empty]
    t = pd.to_numeric(df.loc[~empty, time_col], errors="coerce").to_numpy(dtype=float)

    # Rebuild missing timestamps from the median sample period.
    period = float(np.nanmedian(np.diff(t))) if np.isfinite(t).sum() > 1 else np.nan
    reconstructed = ~np.isfinite(t)
    if reconstructed.any() and np.isfinite(period):
        last = np.nan
        for i in range(len(t)):
            if np.isfinite(t[i]):
                last = t[i]
            else:
                last = (last + period) if np.isfinite(last) else 0.0
                t[i] = last

    orbit_id = f"{satellite}_{sheet_date.isoformat()}" if sheet_date else f"{satellite}_{_slug(sheet)}"
    meta = pd.DataFrame(
        {
            "satellite": satellite,
            "mission": mission,
            "orbit_id": orbit_id,
            "sheet": sheet,
            "date": pd.Timestamp(sheet_date) if sheet_date else pd.NaT,
            "is_ground_test": is_ground_test,
            "sample_idx": np.arange(len(out)),
            "t_rel_s": np.round(t, 3),
            "t_min": np.round(t / 60.0, 4),
            "sample_period_s": round(period, 2) if np.isfinite(period) else np.nan,
            "t_reconstructed": reconstructed,
        },
        index=out.index,
    )
    frame = pd.concat([meta, out[CHANNELS], raw], axis=1).reset_index(drop=True)
    frame["date"] = frame["date"].astype("datetime64[ns]")
    stats = {
        "orbit_id": orbit_id,
        "n_source_rows": len(df),
        "n_empty_rows_dropped": int(empty.sum()),
        "n_values_blanked": blanked,
        "n_ts_reconstructed": int(reconstructed.sum()),
    }
    return frame, stats


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_").upper()


def load_satellite(path: Path, satellite: str, meta: dict) -> tuple[pd.DataFrame, list[dict]]:
    xl = pd.ExcelFile(path)
    ground = set(meta.get("ground_test_sheets", []))
    frames, stats = [], []
    for sheet in xl.sheet_names:
        is_test = sheet in ground
        sheet_date = None if is_test else parse_sheet_date(sheet, meta.get("default_year"))
        if sheet_date is None and not is_test:
            raise ValueError(f"{satellite}: cannot parse a date from sheet name {sheet!r}")
        frame, st = load_sheet(
            xl.parse(sheet),
            satellite=satellite,
            mission=meta["mission"],
            sheet=sheet,
            sheet_date=sheet_date,
            is_ground_test=is_test,
        )
        frames.append(frame)
        stats.append(st)
    return pd.concat(frames, ignore_index=True), stats


def load_all(cfg: Config) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load every configured satellite. Returns (telemetry, per-orbit load stats)."""
    frames, stats = [], []
    for sat, meta in cfg["satellites"].items():
        frame, st = load_satellite(cfg.raw_dir / meta["file"], sat, meta)
        frames.append(frame)
        stats.extend(st)
    df = pd.concat(frames, ignore_index=True)
    # Chronological order per satellite; ground tests last.
    df = df.sort_values(
        ["satellite", "is_ground_test", "date", "orbit_id", "sample_idx"], na_position="last", kind="stable"
    ).reset_index(drop=True)
    return df, pd.DataFrame(stats)
