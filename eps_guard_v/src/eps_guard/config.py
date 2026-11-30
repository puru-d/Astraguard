"""Load the YAML config and resolve project paths."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "eps.yaml"


@dataclass
class Config:
    data: dict[str, Any]
    root: Path

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    @property
    def raw_dir(self) -> Path:
        return self.root / self.data["paths"]["raw_dir"]

    @property
    def processed_dir(self) -> Path:
        return self.root / self.data["paths"]["processed_dir"]


def load_config(path: str | Path | None = None) -> Config:
    path = Path(path) if path else DEFAULT_CONFIG
    with open(path) as fh:
        data = yaml.safe_load(fh)
    # Config files live in <root>/config/, so the root is one level up.
    return Config(data=data, root=path.resolve().parent.parent)
