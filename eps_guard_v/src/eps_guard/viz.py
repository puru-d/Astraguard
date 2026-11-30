"""Plotly figures shared by the notebooks and the web app."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .schema import PANELS, channel_label

# One fixed colour per panel so every chart reads the same way.
PANEL_COLORS = {"py": "#4C78A8", "px": "#F58518", "mz": "#54A24B", "mx": "#B279A2", "pz": "#E45756"}
BATTERY_COLOR = "#17BECF"  # readable on light and dark backgrounds
ECLIPSE_FILL = "rgba(80, 90, 120, 0.15)"


def _eclipse_spans(g: pd.DataFrame, x: str = "t_min") -> list[tuple[float, float]]:
    ecl = g["illumination"].astype(str).eq("eclipse").to_numpy()
    xs = g[x].to_numpy()
    spans, start = [], None
    for i, e in enumerate(ecl):
        if e and start is None:
            start = xs[i]
        if (not e or i == len(ecl) - 1) and start is not None:
            spans.append((start, xs[i]))
            start = None
    return spans


def orbit_timeseries(g: pd.DataFrame, title: str | None = None, height: int = 900) -> go.Figure:
    """Stacked panel/battery time series for one capture, with eclipse shading."""
    rows = [
        ("Panel voltage (V)", "voltage_v"),
        ("Panel current (mA)", "current_ma"),
        ("Panel temp (°C)", "temp_c"),
        ("Battery voltage (V)", "battery_voltage_v"),
        ("Battery current (mA)  − charging / + discharging", "battery_current_ma"),
        ("Battery temp (°C)", "battery_temp_c"),
    ]
    # Enough room between panels for each panel's title, so titles never sit on the panel above.
    fig = make_subplots(rows=len(rows), cols=1, shared_xaxes=True, vertical_spacing=0.06,
                        subplot_titles=[r[0] for r in rows])
    for ann in fig.layout.annotations:            # panel titles: small, left-aligned above each panel
        ann.update(x=0, xanchor="left", font=dict(size=13))
    for i, (_, key) in enumerate(rows, start=1):
        if key.startswith("battery"):
            fig.add_trace(go.Scatter(x=g["t_min"], y=g[key], name=channel_label(key), mode="lines",
                                     line=dict(color=BATTERY_COLOR, width=1.4), showlegend=False), row=i, col=1)
        else:
            for p, face in PANELS.items():
                fig.add_trace(go.Scatter(x=g["t_min"], y=g[f"{p}_{key}"], name=face, legendgroup=face,
                                         showlegend=(i == 1), mode="lines",
                                         line=dict(color=PANEL_COLORS[p], width=1.2)), row=i, col=1)
    for a, b in _eclipse_spans(g):
        fig.add_vrect(x0=a, x1=b, fillcolor=ECLIPSE_FILL, line_width=0, layer="below")
    bad = g[~g["is_valid"]]
    if len(bad):
        for x in bad["t_min"]:
            fig.add_vline(x=x, line=dict(color="#D62728", width=1, dash="dot"))
    fig.update_xaxes(title_text="Minutes since capture start", row=len(rows), col=1)
    fig.update_layout(height=height, hovermode="x unified", margin=dict(l=60, r=20, t=70, b=40),
                      title=dict(text=title or g["orbit_id"].iat[0], x=0, xanchor="left", y=0.995,
                                 yanchor="top", font=dict(size=14)),
                      legend=dict(orientation="h", yanchor="bottom", y=1.04, xanchor="right", x=1,
                                  title="Panel"))
    return fig


SEVERITY_COLORS = {"critical": "#D62728", "warning": "#FF7F0E", "info": "#7F7F7F"}
_ROW_OF = {"voltage_v": 1, "current_ma": 2, "temp_c": 3,
           "battery_voltage_v": 4, "battery_current_ma": 5, "battery_temp_c": 6}


def _row_for(channel: str) -> int | None:
    if channel in _ROW_OF:
        return _ROW_OF[channel]
    suffix = channel.split("_", 1)[-1]
    return _ROW_OF.get(suffix)


def add_events(fig: go.Figure, g: pd.DataFrame, events: pd.DataFrame) -> go.Figure:
    """Overlay rule events on an ``orbit_timeseries`` figure: a band on the affected
    subplot plus a hoverable marker carrying the event message."""
    if events is None or events.empty:
        return fig
    t = g["t_min"].to_numpy()
    for e in events.itertuples():
        color = SEVERITY_COLORS.get(e.severity, "#7F7F7F")
        row = _row_for(e.channel)
        x0, x1 = t[e.start_idx], t[min(e.end_idx, len(t) - 1)]
        if x1 <= x0:
            x1 = x0 + 0.1
        rows = [row] if row else list(range(1, 7))
        for r in rows:
            fig.add_vrect(x0=x0, x1=x1, row=r, col=1, fillcolor=color, opacity=0.18, line_width=0, layer="below")
        if row:
            y = g[e.channel].iloc[e.start_idx:e.end_idx + 1]
            ymark = float(y.max() if e.comparison == ">" else y.min()) if y.notna().any() else None
            if ymark is not None:
                fig.add_trace(go.Scatter(
                    x=[(x0 + x1) / 2], y=[ymark], mode="markers", showlegend=False,
                    marker=dict(symbol="diamond", size=11, color=color, line=dict(color="white", width=1)),
                    hovertemplate=f"<b>{e.event_id} · {e.severity}</b><br>{e.fault_type}<br>{e.message}<extra></extra>",
                ), row=row, col=1)
    return fig


def add_truth(fig: go.Figure, start_t: float, end_t: float, label: str) -> go.Figure:
    """Outline the injected fault window across all subplots."""
    fig.add_vrect(x0=start_t, x1=end_t, line=dict(color="#2CA02C", width=2, dash="dash"),
                  fillcolor="rgba(44,160,44,0.06)", layer="below")
    fig.update_layout(title=f"{fig.layout.title.text} · {label}")
    return fig


def regime_box(df: pd.DataFrame, channel: str, by: str = "satellite") -> go.Figure:
    """Distribution of one channel per satellite, split into sunlit vs eclipse."""
    d = df[df["illumination"].astype(str) != "unknown"]
    fig = px.box(d, x=by, y=channel, color="illumination", points=False,
                 color_discrete_map={"sunlit": "#F2B701", "eclipse": "#3B4B7A"},
                 labels={channel: channel_label(channel)})
    fig.update_layout(height=380, margin=dict(l=60, r=20, t=40, b=40), title=channel_label(channel))
    return fig


def fleet_eclipse(orbits: pd.DataFrame) -> go.Figure:
    """Measured eclipse fraction per capture over time (seasonal / beta-angle effect)."""
    d = orbits[~orbits["is_ground_test"]].copy()
    d["status"] = d["suspect_reason"].notna().map({True: "suspect", False: "normal"})
    fig = px.scatter(d, x="date", y="eclipse_frac", color="satellite", symbol="status",
                     hover_data=["orbit_id", "n_samples", "suspect_reason"],
                     labels={"eclipse_frac": "Fraction of capture in eclipse"})
    fig.update_layout(height=380, margin=dict(l=60, r=20, t=40, b=40), title="Eclipse fraction per capture")
    return fig


VERDICT_COLORS = {"normal": "#3B8F5A", "eclipse": "#4B5A9A", "anomaly": "#D62728"}
VERDICT_NAMES = {"normal": "Normal", "eclipse": "Normal: eclipse-related", "anomaly": "Anomaly"}


def verdict_strip(pred: pd.DataFrame, truth: pd.DataFrame | None = None, height: int | None = None) -> go.Figure:
    """Coloured 5-minute blocks: the system's verdict (and the true answer, when known)."""
    rows = [("Verdict", pred, "pred")] + ([("Truth", truth, "truth")] if truth is not None else [])
    fig = go.Figure()
    shown = set()
    for y, df, col in rows:
        for r in df.itertuples():
            v = getattr(r, col)
            fig.add_trace(go.Bar(
                x=[r.end_min - r.start_min], base=[r.start_min], y=[y], orientation="h",
                marker=dict(color=VERDICT_COLORS[v], line=dict(width=1, color="rgba(255,255,255,0.6)")),
                name=VERDICT_NAMES[v], legendgroup=v, showlegend=v not in shown,
                hovertemplate=f"{y}: {VERDICT_NAMES[v]}<br>{r.start_min:.0f}–{r.end_min:.0f} min"
                              + (f"<br>{r.reason}" if col == "pred" and hasattr(r, "reason") else "") + "<extra></extra>"))
            shown.add(v)
    fig.update_layout(barmode="overlay", height=height or (150 if truth is not None else 110),
                      margin=dict(l=60, r=20, t=10, b=30), xaxis_title="Minutes since recording start",
                      legend=dict(orientation="h", y=1.25, x=0), yaxis=dict(autorange="reversed"))
    return fig


PHASE_COLORS = {"normal": "#3B8F5A", "eclipse": "#4B5A9A", "watching": "#EF9F27", "alarm": "#D62728",
                "recovering": "#D85A30", "resolved": "#1D9E75", "cleared": "#5F5E5A", "mitigated": "#378ADD",
                "escalate": "#791F1F"}
PHASE_NAMES = {"normal": "Normal", "eclipse": "Eclipse", "watching": "Watching", "alarm": "Alarm",
               "recovering": "Recovering", "resolved": "Resolved", "cleared": "Cleared by itself",
               "mitigated": "Mitigated", "escalate": "Escalate"}


def phase_strip(steps: pd.DataFrame, x_max: float) -> go.Figure:
    """One coloured block per live update: how the situation evolved over time."""
    fig = go.Figure()
    prev, shown = 0.0, set()
    for r in steps.itertuples():
        fig.add_trace(go.Bar(x=[max(r.t_min - prev, 0.1)], base=[prev], y=["Status"], orientation="h",
                             marker=dict(color=PHASE_COLORS.get(r.status, "#888780"), line=dict(width=0)),
                             name=PHASE_NAMES.get(r.status, r.status), legendgroup=r.status,
                             showlegend=r.status not in shown,
                             hovertemplate=f"{PHASE_NAMES.get(r.status, r.status)}<br>up to minute {r.t_min:.1f}"
                                           "<extra></extra>"))
        shown.add(r.status)
        prev = r.t_min
    fig.update_layout(barmode="overlay", height=105, margin=dict(l=60, r=20, t=5, b=25),
                      xaxis=dict(range=[0, x_max]), legend=dict(orientation="h", y=1.6, x=0),
                      uirevision="live")
    return fig
