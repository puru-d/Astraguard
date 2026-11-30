"""Unsupervised ML detectors for EPS telemetry, with channel attribution.

Three detectors share one physics-aware feature table:

* ``iforest``  Isolation Forest on robust-scaled features. Attribution: the feature with
               the largest robust |z| in that sample.
* ``pca``      PCA reconstruction error (a linear autoencoder). Attribution: the feature
               with the largest reconstruction error.
* ``virtual``  "Virtual sensors": one gradient-boosted model per channel predicts that
               channel from the *other* channels and context (analytical redundancy).
               Score = largest standardised residual; attribution = that channel.

All are trained on clean captures only. A score threshold is calibrated as a quantile of
clean-data scores; scores above it are turned into events with the same debounce/merge
logic as the rules, so the Phase 3 benchmark scores ML and rules identically.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.ensemble import HistGradientBoostingRegressor, IsolationForest
from sklearn.model_selection import GroupKFold
from threadpoolctl import threadpool_limits

from .schema import BATTERY, CHANNELS, PANEL_CURRENT, PANEL_TEMP, PANEL_VOLTAGE, PANELS

WINDOW_S = 600       # trailing window for panel peaks
THERMAL_S = 1800     # trailing window for the thermal reference
RATIO = 1.14         # battery-current change per mA of panel supply (fitted, see rules)
DEFAULT_LOAD = 250.0

# --------------------------------------------------------------------------- features


def _group_features(g: pd.DataFrame, causal: bool = False) -> pd.DataFrame:
    g = g.sort_values("sample_idx")
    t = g["t_rel_s"].to_numpy(float)
    idx = pd.to_timedelta(t, unit="s")
    f = pd.DataFrame(index=g.index)
    sun = g["illumination"].astype(str).eq("sunlit")
    f["ctx_sunlit"] = sun.astype(float)
    f["ctx_min_since_exit"] = g["min_since_eclipse_exit"].fillna(60).clip(upper=60)
    f["ctx_min_since_entry"] = g["min_since_eclipse_entry"].fillna(60).clip(upper=60)

    def roll(series: pd.Series, window: int, how: str) -> np.ndarray:
        s = pd.Series(series.to_numpy(float), index=idx)
        r = s.rolling(f"{window}s", min_periods=1)
        return getattr(r, how)().to_numpy()

    peaks = {}
    for p in PANELS:
        v, i, tc = g[f"{p}_voltage_v"], g[f"{p}_current_ma"], g[f"{p}_temp_c"]
        f[f"{p}_v"], f[f"{p}_i"], f[f"{p}_t"] = v, i, tc
        peaks[p] = roll(v, WINDOW_S, "max")
        f[f"{p}_v_peak"] = peaks[p]
        f[f"{p}_i_peak"] = roll(i, WINDOW_S, "max")
    peak_df = pd.DataFrame(peaks, index=g.index)
    for p in PANELS:
        sib = peak_df.drop(columns=p).median(axis=1).replace(0, np.nan)
        f[f"{p}_v_ratio"] = (peak_df[p] / sib).clip(0, 3)

    vb, ib, tb = g["battery_voltage_v"], g["battery_current_ma"], g["battery_temp_c"]
    f["bat_v"], f["bat_i"], f["bat_t"] = vb, ib, tb
    f["bat_i_mean5"] = roll(ib, 300, "mean")
    f["bat_v_mean5"] = roll(vb, 300, "mean")

    supply = g[PANEL_CURRENT].sum(axis=1, min_count=1)
    ecl = ib[(~sun).to_numpy()].dropna()
    # v2 uses only earlier eclipse measurements. Keep the original default for
    # reproducing the colleague's frozen batch experiment.
    if causal:
        eclipse_current = ib.where(~sun).shift(1)
        load = eclipse_current.expanding(min_periods=30).median().fillna(DEFAULT_LOAD)
    else:
        load = float(ecl.median()) if len(ecl) >= 30 else DEFAULT_LOAD
    f["phy_supply"] = supply
    f["phy_balance_resid"] = ib - (load - RATIO * supply)
    f["phy_balance_resid_mean5"] = roll(f["phy_balance_resid"], 300, "mean")
    ptemp = g[PANEL_TEMP].mean(axis=1)
    f["phy_panel_temp_mean"] = ptemp
    f["phy_tbatt_vs_panels30"] = tb - roll(ptemp, THERMAL_S, "mean")
    return f


def build_features(df: pd.DataFrame, key: str = "orbit_id", causal: bool = False) -> pd.DataFrame:
    """Feature table aligned to ``df.index``. Works on real or injected telemetry."""
    parts = [_group_features(g, causal=causal) for _, g in df.groupby(key, sort=False)]
    return pd.concat(parts).loc[df.index]


# Which channels each feature carries information from (for attribution and leakage).
def feature_channels(feature: str) -> list[str]:
    head = feature.split("_", 1)[0]
    if head in PANELS:
        q = feature.split("_")[1]
        if feature.endswith("_v_ratio"):
            return [f"{head}_voltage_v"] + [c for c in PANEL_VOLTAGE if not c.startswith(head)]
        return [{"v": f"{head}_voltage_v", "i": f"{head}_current_ma", "t": f"{head}_temp_c"}[q]]
    if head == "bat":
        q = feature.split("_")[1]
        return [{"v": "battery_voltage_v", "i": "battery_current_ma", "t": "battery_temp_c"}[q]]
    if feature.startswith("ctx_"):
        return list(PANEL_VOLTAGE)  # illumination is derived from panel voltages
    if feature == "phy_supply":
        return list(PANEL_CURRENT)
    if feature.startswith("phy_balance"):
        return ["battery_current_ma", *PANEL_CURRENT]
    if feature == "phy_panel_temp_mean":
        return list(PANEL_TEMP)
    if feature == "phy_tbatt_vs_panels30":
        return ["battery_temp_c", *PANEL_TEMP]
    raise KeyError(feature)


# --------------------------------------------------------------------------- detectors


@dataclass
class _Scaler:
    center: pd.Series = None
    scale: pd.Series = None
    fill: pd.Series = None

    def fit(self, X: pd.DataFrame) -> "_Scaler":
        self.center = X.median()
        mad = (X - self.center).abs().median() * 1.4826
        iqr = (X.quantile(0.9) - X.quantile(0.1)) / 2.563
        self.scale = mad.where(mad > 1e-6, iqr).where(lambda s: s > 1e-6, 1.0)
        self.fill = self.center
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        return ((X.fillna(self.fill) - self.center) / self.scale).clip(-50, 50)


@dataclass
class Detector:
    name: str
    features: list[str] = field(default_factory=list)
    threshold: float = np.inf

    def fit(self, F: pd.DataFrame, groups: np.ndarray) -> "Detector":
        raise NotImplementedError

    def score(self, F: pd.DataFrame, groups=None) -> tuple[np.ndarray, np.ndarray]:
        """Return (anomaly score per sample, attributed channel per sample)."""
        raise NotImplementedError

    def calibrate(self, F_clean: pd.DataFrame, q: float, groups=None) -> float:
        s, _ = self.score(F_clean, groups)
        self.threshold = float(np.nanquantile(s, q))
        return self.threshold


def _top_channel(contrib: np.ndarray, features: list[str]) -> np.ndarray:
    primary = np.array([feature_channels(f)[0] for f in features], dtype=object)
    return primary[np.nanargmax(np.nan_to_num(contrib, nan=-np.inf), axis=1)]


@dataclass
class IForestDetector(Detector):
    name: str = "iforest"
    seed: int = 0

    def fit(self, F, groups):
        self.features = list(F.columns)
        self.scaler = _Scaler().fit(F)
        Z = self.scaler.transform(F)
        self.model = IsolationForest(n_estimators=300, max_samples=2048, random_state=self.seed, n_jobs=-1).fit(Z)
        return self

    def score(self, F, groups=None):
        Z = self.scaler.transform(F[self.features])
        s = -self.model.score_samples(Z)
        return s, _top_channel(Z.abs().to_numpy(), self.features)


@dataclass
class PCADetector(Detector):
    name: str = "pca"
    variance: float = 0.95

    def fit(self, F, groups):
        self.features = list(F.columns)
        self.scaler = _Scaler().fit(F)
        Z = self.scaler.transform(F).clip(-10, 10)
        self.model = PCA(n_components=self.variance, svd_solver="full").fit(Z.to_numpy())
        return self

    def score(self, F, groups=None):
        Z = self.scaler.transform(F[self.features]).clip(-10, 10).to_numpy()
        R = Z - self.model.inverse_transform(self.model.transform(Z))
        err = R ** 2
        return err.sum(axis=1), _top_channel(err, self.features)


@dataclass
class VirtualSensorDetector(Detector):
    """Predict each channel from everything that does not contain it.

    Residuals are smoothed over ``smooth_n`` samples (a few minutes) because the faults
    this targets are persistent biases, while prediction errors on clean data are short
    (e.g. the moment a face turns into the Sun). Each channel is then scaled by the
    ``tail_q`` quantile of its own smoothed out-of-fold residual on clean data, so a score
    of 1 means "as unusual as the worst 0.1 % of clean data for that channel".
    """

    name: str = "virtual"
    targets: list[str] = field(default_factory=lambda: list(CHANNELS))
    folds: int = 5
    smooth_n: int = 30
    tail_q: float = 0.999
    seed: int = 0

    def _inputs(self, target: str) -> list[str]:
        return [f for f in self.features if target not in feature_channels(f)]

    @staticmethod
    def _target_feature(target: str) -> str:
        if target in BATTERY:
            return {"battery_voltage_v": "bat_v", "battery_current_ma": "bat_i", "battery_temp_c": "bat_t"}[target]
        p, q = target.split("_", 1)
        return p + "_" + {"voltage_v": "v", "current_ma": "i", "temp_c": "t"}[q]

    def _model(self) -> HistGradientBoostingRegressor:
        return HistGradientBoostingRegressor(max_iter=150, learning_rate=0.08, early_stopping=False,
                                             random_state=self.seed)

    def _smooth(self, R: pd.DataFrame, groups) -> pd.DataFrame:
        g = groups if groups is not None else np.zeros(len(R))
        return R.groupby(np.asarray(g), sort=False).transform(
            lambda x: x.rolling(self.smooth_n, min_periods=max(3, self.smooth_n // 6)).mean())

    def fit(self, F, groups):
        self.features = list(F.columns)
        self.models = {}
        gkf = GroupKFold(n_splits=min(self.folds, len(np.unique(groups))))
        oof_r = pd.DataFrame(np.nan, index=F.index, columns=self.targets)
        # Single-threaded boosting is ~6x faster here than oversubscribed OpenMP.
        with threadpool_limits(1):
            for tgt in self.targets:
                y = F[self._target_feature(tgt)]
                ok = y.notna().to_numpy()
                X, yv, gv = F.loc[ok, self._inputs(tgt)], y[ok].to_numpy(), groups[ok]
                # Out-of-fold residuals: honest clean-data behaviour for scaling/calibration.
                oof = np.full(len(yv), np.nan)
                for tr, te in gkf.split(X, yv, gv):
                    oof[te] = self._model().fit(X.iloc[tr], yv[tr]).predict(X.iloc[te])
                oof_r.loc[ok, tgt] = yv - oof
                self.models[tgt] = self._model().fit(X, yv)
        sm = self._smooth(oof_r, groups).abs()
        self.scale = {t: max(float(np.nanquantile(sm[t], self.tail_q)), 1e-6) for t in self.targets}
        Z = sm / pd.Series(self.scale)
        self.oof_score = np.nanmax(np.nan_to_num(Z.to_numpy(), nan=0.0), axis=1)
        return self

    def calibrate(self, F_clean: pd.DataFrame | None = None, q: float = 0.999, groups=None) -> float:
        """Calibrate on out-of-fold clean scores (pass F_clean only for other data)."""
        s = self.oof_score if F_clean is None else self.score(F_clean, groups)[0]
        self.threshold = float(np.nanquantile(s, q))
        return self.threshold

    def residuals(self, F: pd.DataFrame) -> pd.DataFrame:
        """Raw residuals (measured - predicted) per channel, in channel units."""
        out = {}
        with threadpool_limits(1):
            for tgt, m in self.models.items():
                out[tgt] = F[self._target_feature(tgt)].to_numpy() - m.predict(F[self._inputs(tgt)])
        return pd.DataFrame(out, index=F.index)

    def channel_scores(self, F: pd.DataFrame, groups=None) -> pd.DataFrame:
        return self._smooth(self.residuals(F), groups).abs() / pd.Series(self.scale)

    def score(self, F, groups=None):
        Z = self.channel_scores(F, groups)
        arr = np.nan_to_num(Z.to_numpy(), nan=0.0)
        return arr.max(axis=1), np.array(Z.columns, dtype=object)[arr.argmax(axis=1)]


DETECTORS = {"iforest": IForestDetector, "pca": PCADetector, "virtual": VirtualSensorDetector}

# --------------------------------------------------------------------------- events


def events_from_scores(df: pd.DataFrame, score: np.ndarray, top: np.ndarray, threshold: float,
                       detector: str, min_duration_s: float = 120, merge_gap_s: float = 60,
                       key: str = "orbit_id") -> pd.DataFrame:
    """Turn per-sample scores into rule-style events (debounced, merged, attributed)."""
    from .rules import EVENT_COLUMNS, _runs

    rows = []
    d = df.assign(_score=score, _top=top)
    for oid, g in d.groupby(key, sort=False):
        g = g.sort_values("sample_idx")
        t = g["t_rel_s"].to_numpy(float)
        period = float(g["sample_period_s"].iat[0]) if np.isfinite(g["sample_period_s"].iat[0]) else 10.0
        s = g["_score"].to_numpy()
        for a, b in _runs(s > threshold, t, merge_gap_s):
            dur = t[b] - t[a] + period
            if dur < min_duration_s:
                continue
            seg = g.iloc[a:b + 1]
            above = seg[seg["_score"] > threshold]
            ch = above["_top"].value_counts().index[0]
            chans = ",".join(above["_top"].value_counts().index[:3])
            k = int(np.argmax(seg["_score"].to_numpy()))
            regime = seg["illumination"].astype(str).value_counts().index[0]
            rows.append({
                "orbit_id": oid, "satellite": g["satellite"].iat[0], "capture_status": "normal",
                "rule_id": f"ml_{detector}", "fault_type": "out_of_family", "severity": "warning",
                "channel": ch, "channels": chans, "start_idx": int(a), "end_idx": int(b),
                "start_t_min": round(t[a] / 60, 3), "end_t_min": round(t[b] / 60, 3),
                "duration_s": round(float(dur), 1), "n_samples": int(b - a + 1), "illumination": regime,
                "comparison": ">", "peak_value": round(float(seg["_score"].iat[k]), 3),
                "threshold": round(float(threshold), 3), "median_value": round(float(seg["_score"].median()), 3),
                "message": f"{detector} anomaly score {seg['_score'].iat[k]:.2f} above {threshold:.2f} "
                           f"for {dur:.0f} s; most unusual channel: {ch}",
            })
    ev = pd.DataFrame(rows, columns=EVENT_COLUMNS[1:])
    ev.insert(0, "event_id", [f"ML{detector[:2].upper()}{i:05d}" for i in range(len(ev))])
    return ev


def combine_with_rules(rule_events: pd.DataFrame, ml_events: pd.DataFrame) -> pd.DataFrame:
    """Hybrid: keep every rule event; add ML events only where no rule event overlaps them
    in the same run (the rules explain those already, with a specific fault type)."""
    keep = []
    by_run = {k: g for k, g in rule_events.groupby("orbit_id")}
    for e in ml_events.itertuples():
        r = by_run.get(e.orbit_id)
        overlap = r is not None and ((r["start_idx"] <= e.end_idx) & (r["end_idx"] >= e.start_idx)
                                     & (r["severity"] != "info")).any()
        keep.append(not overlap)
    return pd.concat([rule_events, ml_events[keep]], ignore_index=True)
