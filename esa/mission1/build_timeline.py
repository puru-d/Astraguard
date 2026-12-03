"""Build the full per-minute ESA Mission 1 feature timeline for live replay.

Reproduces the feature pipeline of multi_variate_mission1_261026.ipynb (steps 1-3)
on the complete timeline. The notebook's undersampling step is intentionally
skipped so that every active minute is kept for scenario replay.
"""
import gc
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"G:\My Drive\AstraGuardAI\Data\ESA-Mission1\ESA-Mission1")
OUT = Path(__file__).resolve().parent / "timeline_mission1.parquet"


def load_pickle_series(path: Path) -> pd.Series:
    with open(path, "rb") as f:
        return pd.DataFrame(pickle.load(f)).iloc[:, 0]


def main() -> None:
    df_channels = pd.read_csv(ROOT / "channels.csv")
    tc_file = ROOT / "telecommands.csv"
    df_telecommands = pd.read_csv(tc_file) if tc_file.exists() else pd.DataFrame(columns=["Telecommand", "Priority"])
    df_anomalies = pd.read_csv(ROOT / "anomaly_types.csv")
    df_labels = pd.read_csv(ROOT / "labels.csv")

    df_labels = pd.merge(df_labels, df_anomalies[["ID", "Category"]], on="ID", how="left")
    df_labels["StartTime"] = pd.to_datetime(df_labels["StartTime"], utc=True).dt.tz_localize(None)
    df_labels["EndTime"] = pd.to_datetime(df_labels["EndTime"], utc=True).dt.tz_localize(None)

    # Step 1.8: telecommand -> subsystem correlation (first 20 activations, 5-minute window).
    sensor_cache = {}
    for channel_id in df_channels["Channel"].unique():
        ch_path = ROOT / "channels" / channel_id / channel_id
        if ch_path.exists():
            sensor_cache[channel_id] = load_pickle_series(ch_path).resample("1min").mean().ffill()

    tc_map = {}
    for tc_id in df_telecommands["Telecommand"].unique():
        tc_path = ROOT / "telecommands" / tc_id / tc_id
        if not tc_path.exists():
            tc_map[tc_id] = "Uncorrelated_Subsystem"
            continue
        tc_series = load_pickle_series(tc_path).resample("1min").max().fillna(0)
        activations = tc_series[tc_series == 1].index
        if len(activations) == 0:
            tc_map[tc_id] = "Uncorrelated_Subsystem"
            continue
        best_sub, best_var = "Uncorrelated_Subsystem", -1.0
        for channel_id, s_data in sensor_cache.items():
            total = 0.0
            for t in activations[:20]:
                window = s_data.loc[t : t + pd.Timedelta(minutes=5)]
                if len(window) > 1:
                    total += np.var(window.values)
            if total > best_var:
                best_var = total
                best_sub = df_channels.loc[df_channels["Channel"] == channel_id, "Subsystem"].values[0]
        tc_map[tc_id] = best_sub
    del sensor_cache
    gc.collect()
    print(f"Linked {len(tc_map)} telecommands to subsystems")

    # Step 2: subsystem matrix on a minute grid spanning all channels.
    starts, ends = [], []
    for channel_id in df_channels["Channel"].unique():
        ch_path = ROOT / "channels" / channel_id / channel_id
        if ch_path.exists():
            idx = pd.to_datetime(load_pickle_series(ch_path).index)
            starts.append(idx[0])
            ends.append(idx[-1])
    grid = pd.date_range(min(starts).floor("1min"), max(ends).ceil("1min"), freq="1min")
    df = pd.DataFrame(index=grid)

    actual_subsystems = sorted(s for s in df_channels["Subsystem"].unique() if pd.notna(s))
    default_sub = "Uncorrelated_Subsystem"
    mapping = {s: (f"{s}_Sensors", f"{s}_Cmds") for s in actual_subsystems}
    mapping[default_sub] = (f"{default_sub}_Sensors", f"{default_sub}_Cmds")
    subsystem_features = [mapping[s][0] for s in actual_subsystems] + [mapping[default_sub][0]]
    subsystem_commands = [mapping[s][1] for s in actual_subsystems] + [mapping[default_sub][1]]

    for c in subsystem_features:
        df[c] = 0.0
    for c in subsystem_commands:
        df[c] = np.int8(0)
    counts = {k: 0 for k in mapping}

    for _, row in df_channels.iterrows():
        channel_id, sub_id = row["Channel"], row["Subsystem"]
        ch_path = ROOT / "channels" / channel_id / channel_id
        if not ch_path.exists() or sub_id not in mapping:
            continue
        s = load_pickle_series(ch_path)
        s.index = pd.to_datetime(s.index).tz_localize(None)
        resampled = s.resample("1min").mean().reindex(grid).ffill().fillna(0)
        df[mapping[sub_id][0]] += resampled.values
        counts[sub_id] += 1
        del s, resampled
    for sub_id, n in counts.items():
        if n > 0:
            df[mapping[sub_id][0]] /= n
    print("Subsystem sensor matrix built")

    for tc_id in df_telecommands["Telecommand"].unique():
        tc_path = ROOT / "telecommands" / tc_id / tc_id
        if not tc_path.exists():
            continue
        s = load_pickle_series(tc_path)
        s.index = pd.to_datetime(s.index).tz_localize(None)
        resampled = s.resample("1min").max().reindex(grid).fillna(0).astype(np.int8).values
        sub = tc_map.get(tc_id, default_sub)
        if sub not in mapping:
            sub = default_sub
        df[mapping[sub][1]] |= resampled
    print("Telecommand matrix built")

    # Step 3: rolling features and silence tracker on the active-telemetry rows only (as in the notebook).
    active = df[(df[subsystem_features] != 0.0).any(axis=1)].copy()
    extracted = []
    for s_col in subsystem_features:
        vol = f"{s_col}_volatility_10m"
        roc = f"{s_col}_rate_of_change"
        trend = f"{s_col}_trend_60m"
        mx = f"{s_col}_max_60m"
        active[vol] = active[s_col].rolling(10, min_periods=1).std().fillna(0)
        active[roc] = active[s_col].diff().fillna(0)
        active[trend] = active[s_col].rolling(60, min_periods=1).mean().fillna(0)
        active[mx] = active[s_col].rolling(60, min_periods=1).max().fillna(0)
        extracted.extend([vol, roc, trend, mx])

    any_cmd = active[subsystem_commands].max(axis=1)
    active["minutes_since_last_command"] = 9999.0
    if any_cmd.sum() > 0:
        t = pd.Series(active.index, index=active.index)
        last_cmd = t.where(any_cmd == 1).ffill()
        active["minutes_since_last_command"] = ((t - last_cmd).dt.total_seconds() / 60.0).fillna(9999)
    extracted.append("minutes_since_last_command")

    # Label: same category-to-int mapping and interval rule as the notebook.
    categories = df_anomalies["Category"].dropna().unique()
    cat_to_label = {c: i + 1 for i, c in enumerate(categories)}
    active["label"] = 0
    for _, row in df_labels.iterrows():
        mask = (active.index >= row["StartTime"]) & (active.index <= row["EndTime"])
        active.loc[mask, "label"] = cat_to_label[row["Category"]]
    active["target_binary"] = (active["label"] > 0).astype(np.int8)

    feature_cols = subsystem_features + subsystem_commands + extracted
    out = active[feature_cols + ["label", "target_binary"]].astype(
        {c: np.float32 for c in feature_cols}
    )
    out.index.name = "timestamp"
    out.to_parquet(OUT)
    print(f"Wrote {OUT} rows={len(out)} anomaly_rows={int(out['target_binary'].sum())} cols={out.shape[1]}")


if __name__ == "__main__":
    main()
