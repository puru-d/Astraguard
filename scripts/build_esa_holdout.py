"""Freeze the chronological ESA Mission 1 holdout before scoring; does not use model outputs."""
import hashlib
import json

import pandas as pd

from astraguard.config import REPORT_DIR, ROOT

SCORED = ROOT / "esa/mission1/scored_chronological.parquet"
TRAIN_REPORT = REPORT_DIR / "esa_chronological_model.json"
HOLDOUT_START = "2012-01-01"
HOLDOUT_END = "2014-01-01"


def main():
    path = ROOT / "benchmarks/esa_mission1_holdout_v2.json"
    if path.exists():
        print("Reusing existing frozen manifest:", path)
        return
    train = json.loads(TRAIN_REPORT.read_text())
    scored = pd.read_parquet(SCORED, columns=["target_binary"])
    window = scored[(scored.index >= HOLDOUT_START) & (scored.index < HOLDOUT_END)]
    benchmark = {
        "name": "ESA Mission 1 chronological holdout v2",
        "kind": "external_mission_telemetry_anonymised_labels",
        "frozen_before_first_scoring": True,
        "split_rule": "Chronological: holdout is the calendar window [holdout_start, holdout_end). Rows are never shuffled.",
        "holdout_start": HOLDOUT_START,
        "holdout_end": HOLDOUT_END,
        "training_window": train["training_window"],
        "threshold_window": train["threshold_window"],
        "scored_input_sha256": hashlib.sha256(SCORED.read_bytes()).hexdigest(),
        "rows": int(len(window)),
        "anomalous_rows": int(window["target_binary"].sum()),
        "primary_threshold": train["chosen_threshold"],
        "threshold_source": "Chosen by F1 on the 2010-2011 validation window (scripts/train_esa_chronological.py)",
        "label_source": "target_binary from esa/mission1/timeline_mission1.parquet (ESA labels.csv, anonymised channels)",
        "limitations": "Model trained on 2000-2009 only; threshold chosen on 2010-2011; holdout 2012-2013 untouched until scoring. The earlier v1 champion used a random split across all years and is reported only as a contaminated comparison. Subsystem names are not revealed, so no subsystem-level claims are made. Labels may include overlapping id_134 rows.",
    }
    content = json.dumps(benchmark, indent=2).encode()
    path.write_bytes(content)
    path.with_suffix(".sha256").write_text(hashlib.sha256(content).hexdigest() + "\n")
    print("Frozen holdout", benchmark["rows"], "rows,", benchmark["anomalous_rows"], "anomalous, at", path)


if __name__ == "__main__":
    main()
