"""Download bounded real telemetry and NASA references, with provenance/checksums."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import urllib.request
from astraguard.config import ROOT

CHANNELS = ("P-1", "P-4", "T-1", "T-4", "M-1", "P-10")
MIRROR = "https://huggingface.co/datasets/appleparan/telemanom/resolve/main/"
REFERENCES = {
    "nasa-power": "https://www.nasa.gov/smallsat-institute/sst-soa/power-subsystems/",
    "nasa-attitude": "https://www.nasa.gov/smallsat-institute/sst-soa/guidance-navigation-and-control/",
}

def fetch(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "AstraGuard-Academic-Prototype/0.1"})
    with urllib.request.urlopen(req, timeout=90) as response:
        content = response.read(30_000_000)
        if response.read(1):
            raise ValueError("Download exceeds 30 MB bound")
    temp = dest.with_suffix(dest.suffix + ".partial")
    temp.write_bytes(content)
    temp.replace(dest)
    return {"url": url, "path": str(dest.relative_to(ROOT)), "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest(), "retrieved_utc": datetime.now(timezone.utc).isoformat()}

def main():
    from bs4 import BeautifulSoup
    import numpy as np
    parser = argparse.ArgumentParser()
    parser.add_argument("--references-only", action="store_true")
    args = parser.parse_args()
    manifest = {"original_dataset": "https://github.com/khundman/telemanom", "mirror": MIRROR, "purpose": "Detection benchmark only; no Aurora fault/recovery labels", "channels_preselected_before_training": list(CHANNELS), "files": []}
    if not args.references_only:
        base = ROOT / "data/raw/telemanom"
        manifest["files"].append(fetch("https://raw.githubusercontent.com/khundman/telemanom/master/labeled_anomalies.csv", base / "labeled_anomalies.csv"))
        for split in ("train", "test"):
            for ch in CHANNELS:
                dest = base / split / (ch + ".npy")
                entry = fetch(MIRROR + f"data/data/{split}/{ch}.npy", dest)
                arr = np.load(dest, allow_pickle=False)
                if arr.ndim != 2 or not np.isfinite(arr).all():
                    raise ValueError(f"Invalid telemetry array: {ch}/{split}")
                entry["shape"] = list(arr.shape)
                manifest["files"].append(entry)
                print(split, ch, arr.shape)
        (base / "manifest.json").write_text(json.dumps(manifest, indent=2))
    refs = []
    for name, url in REFERENCES.items():
        dest = ROOT / "knowledge/references" / (name + ".html")
        entry = fetch(url, dest)
        soup = BeautifulSoup(dest.read_text(), "html.parser")
        article = soup.find("article") or soup.find("main") or soup
        for el in article.select("script, style, nav, header, footer"):
            el.decompose()
        (dest.with_suffix(".txt")).write_text(article.get_text("\n", strip=True))
        refs.append(entry)
    (ROOT / "knowledge/references/manifest.json").write_text(json.dumps(refs, indent=2))
    print("Downloaded references and wrote provenance manifests.")

if __name__ == "__main__":
    main()
