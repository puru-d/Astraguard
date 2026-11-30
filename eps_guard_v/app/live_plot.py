"""A Plotly chart that updates in place.

``st.plotly_chart`` identifies a chart by its full content, so a chart whose data changes every
second is removed and rebuilt every second (visible flicker). This tiny component keeps one chart
on the page and applies new data with ``Plotly.react`` instead. Plotly's JavaScript is copied from
the installed plotly package, so it works offline.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import streamlit.components.v1 as components

_DIR = Path(__file__).parent / "components" / "live_plot"


def _ensure_plotly_js() -> None:
    js = _DIR / "plotly.min.js"
    if not js.exists():
        import plotly

        shutil.copyfile(Path(plotly.__file__).parent / "package_data" / "plotly.min.js", js)


_ensure_plotly_js()
_component = components.declare_component("live_plot", path=str(_DIR))


def live_plot(fig, key: str, height: int | None = None) -> None:
    """Show ``fig``; with the same ``key`` on the next run, the existing chart is updated in place."""
    h = int(height or fig.layout.height or 400)
    _component(fig=fig.to_json(), height=h, key=key, default=None)
