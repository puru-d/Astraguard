"""Fault catalogue: human-readable meaning and first checks for each fault_type."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd
import yaml

from .config import Config


@lru_cache(maxsize=4)
def _load(path: str) -> dict:
    with open(path) as fh:
        return yaml.safe_load(fh)


def load_catalogue(cfg: Config) -> dict[str, dict]:
    return _load(str(Path(cfg.root) / "config" / "faults.yaml"))


def annotate(events: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Add fault title and subsystem columns to an events table."""
    cat = load_catalogue(cfg)
    out = events.copy()
    out["fault_title"] = out["fault_type"].map(lambda f: cat.get(f, {}).get("title", f))
    out["subsystem"] = out["fault_type"].map(lambda f: cat.get(f, {}).get("subsystem", "unknown"))
    return out
