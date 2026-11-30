"""Export the preserved Aurora explorer; EPS v2 requires the live Python API."""
import json
import shutil
from astraguard.config import ROOT

def main():
    dist = ROOT / "sites/astraguard-explorer/dist"
    (dist / "assets").mkdir(parents=True, exist_ok=True)
    (dist / "data").mkdir(exist_ok=True)
    shutil.copy2(ROOT / "web/legacy/index.html", dist / "index.html")
    for name in ("style.css", "app.js"):
        shutil.copy2(ROOT / "web/legacy" / name, dist / "assets" / name)
    shutil.copy2(ROOT / "knowledge/procedures.json", dist / "data/procedures.json")
    shutil.copy2(ROOT / "reports/recorded_incident.json", dist / "data/recorded-incident.json")
    reports = {name: json.loads((ROOT / "reports" / (name + ".json")).read_text()) for name in ("real_telemetry_results", "synthetic_results", "comparison_results", "repeatability_results") if (ROOT / "reports" / (name + ".json")).exists()}
    if reports.get("repeatability_results"):
        reports["repeatability_results"].pop("trials", None)
    (dist / "data/results.json").write_text(json.dumps(reports))
    print("Exported measured results and actual recorded baseline trace to", dist)

if __name__ == "__main__":
    main()
