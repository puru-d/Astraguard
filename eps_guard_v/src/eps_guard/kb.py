"""Knowledge base for the RAG step: ingest, chunk, index and retrieve.

Sources (all under ``knowledge/`` plus the fault catalogue):
  * ``knowledge/authored/*.md``  project notes written for this project
  * ``config/faults.yaml``       one passage per fault type (meaning, causes, checks, actions)
  * ``knowledge/generated``      fleet baseline facts computed from the processed data
  * ``knowledge/external/*``     documents the user adds (md, txt, pdf)

Markdown is split by ``##`` headings (long sections are split further with overlap). A
heading can carry ``<!-- faults: a, b -->`` to say which fault types it covers; retrieval
boosts passages tagged with the incident's fault type. Ranking is BM25 (local, no model
download) plus that tag boost.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import yaml
from rank_bm25 import BM25Okapi

from .config import Config

MAX_CHARS = 1400
OVERLAP = 200
TAG_BOOST = 0.35
_TAG_RE = re.compile(r"<!--\s*faults:\s*([^>]*)-->")
_WORD = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*")
_STOP = set("a an the of to in on for and or is are be by with as at from that this it its if not no "
            "than then so such into over about can may when while which what how per".split())


@dataclass
class Passage:
    pid: str
    title: str
    source: str            # human-readable citation
    path: str
    kind: str              # authored | catalogue | generated | external
    text: str
    faults: list[str] = field(default_factory=list)


def tokenize(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP and len(w) > 1]


def _front_matter(text: str) -> tuple[dict, str]:
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            return yaml.safe_load(text[3:end]) or {}, text[end + 4:]
    return {}, text


def _split(text: str) -> list[str]:
    text = text.strip()
    if len(text) <= MAX_CHARS:
        return [text]
    parts, start = [], 0
    while start < len(text):
        end = min(len(text), start + MAX_CHARS)
        cut = text.rfind(". ", start + MAX_CHARS // 2, end) if end < len(text) else end
        end = cut + 1 if cut > start else end
        parts.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - OVERLAP, start + 1)
    return parts


def _markdown_passages(path: Path, kind: str, root: Path) -> list[Passage]:
    meta, body = _front_matter(path.read_text())
    doc_title = meta.get("title", path.stem.replace("_", " "))
    source = meta.get("source", str(path.relative_to(root)))
    sections = re.split(r"(?m)^##\s+", body)
    out = []
    for k, sec in enumerate(sections):
        if not sec.strip():
            continue
        heading, _, content = sec.partition("\n")
        if k == 0 and not body.lstrip().startswith("##"):
            heading, content = "Introduction", sec
            content = re.sub(r"(?m)^#\s+.*$", "", content)
        tags = _TAG_RE.search(content)
        faults = [t.strip() for t in tags.group(1).split(",")] if tags else []
        content = _TAG_RE.sub("", content).strip()
        if len(content) < 40:
            continue
        for j, chunk in enumerate(_split(content)):
            pid = f"{path.stem}#{_slug(heading)}" + (f"-{j}" if j else "")
            out.append(Passage(pid, f"{doc_title} › {heading.strip()}", f"{source} §{heading.strip()}",
                               str(path.relative_to(root)), kind, chunk, faults))
    return out


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]


def _catalogue_passages(cfg: Config) -> list[Passage]:
    cat = yaml.safe_load((cfg.root / "config" / "faults.yaml").read_text())
    out = []
    for ft, f in cat.items():
        text = (f"{f['title']} ({f['subsystem']}). {f['description'].strip()} "
                f"Likely causes: {'; '.join(f.get('likely_causes', []))}. "
                f"First checks: {'; '.join(f.get('first_checks', []))}. "
                f"Operator actions: {'; '.join(f.get('operator_actions', []))}.")
        out.append(Passage(f"catalogue#{ft}", f"Fault catalogue › {f['title']}",
                           f"EPS Guard fault catalogue (config/faults.yaml) §{ft}", "config/faults.yaml",
                           "catalogue", text, [ft]))
    return out


def _pdf_passages(path: Path, root: Path) -> list[Passage]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    out = []
    for i, page in enumerate(reader.pages, start=1):
        text = re.sub(r"\s+", " ", page.extract_text() or "").strip()
        for j, chunk in enumerate(_split(text) if len(text) > 80 else []):
            out.append(Passage(f"{path.stem}#p{i}" + (f"-{j}" if j else ""), f"{path.stem} › page {i}",
                               f"{path.name}, page {i}", str(path.relative_to(root)), "external", chunk))
    return out


def generate_fleet_facts(cfg: Config) -> Path | None:
    """Write knowledge/generated/fleet_baseline.md from the processed data (if present)."""
    import pandas as pd

    p = cfg.processed_dir / "orbits.parquet"
    if not p.exists():
        return None
    orb = pd.read_parquet(p)
    normal = orb[~orb["is_ground_test"] & orb["suspect_reason"].isna()]
    lines = ["---", "title: Fleet baseline from this project's data (generated)",
             "source: EPS Guard processed telemetry (generated by eps-guard kb)", "---", "",
             "# Fleet baseline", "", "## Captures and eclipse", "<!-- faults: all -->"]
    per = normal.groupby("satellite").agg(captures=("orbit_id", "count"), ecl=("eclipse_frac", "median"),
                                          vmin=("vbat_min", "min"), tmax=("tbatt_max_c", "max"))
    for sat, r in per.iterrows():
        lines.append(f"{sat}: {r.captures} normal captures, median eclipse fraction {r.ecl:.0%}, "
                     f"lowest battery voltage {r.vmin:.2f} V, highest battery temperature {r.tmax:.1f} °C.")
    lines += ["", "## Known faults and reviewed events", "<!-- faults: all -->"]
    for f in cfg.get("known_faults", []):
        lines.append(f"{f['satellite']}: {f['fault_type']} on {', '.join(f['channels'])} - {f['note']}.")
    for oid, why in (cfg.get("suspect_orbits") or {}).items():
        lines.append(f"Suspect capture {oid}: {why}.")
    out = cfg.root / "knowledge" / "generated" / "fleet_baseline.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    return out


def load_passages(cfg: Config) -> list[Passage]:
    root = cfg.root
    kb = root / "knowledge"
    out = _catalogue_passages(cfg)
    for kind in ("authored", "generated", "external"):
        d = kb / kind
        if not d.exists():
            continue
        for path in sorted(d.rglob("*")):
            if path.name.lower() == "readme.md" or not path.is_file():
                continue
            if path.suffix.lower() in (".md", ".txt"):
                out += _markdown_passages(path, kind, root)
            elif path.suffix.lower() == ".pdf":
                out += _pdf_passages(path, root)
    return out


class Retriever:
    def __init__(self, passages: list[Passage]):
        self.passages = passages
        self.bm25 = BM25Okapi([tokenize(p.title + " " + p.text) for p in passages])

    def search(self, query: str, fault_type: str | None = None, k: int = 6,
               min_per_kind: dict | None = None) -> list[tuple[Passage, float]]:
        s = np.asarray(self.bm25.get_scores(tokenize(query)), dtype=float)
        s = s / s.max() if s.max() > 0 else s
        if fault_type:
            s = s + np.array([TAG_BOOST if fault_type in p.faults else (0.05 if "all" in p.faults else 0.0)
                              for p in self.passages])
        order = list(np.argsort(-s))
        picked = []
        # always include the catalogue entry for the diagnosed fault type
        if fault_type:
            cat = next((i for i, p in enumerate(self.passages) if p.pid == f"catalogue#{fault_type}"), None)
            if cat is not None:
                picked.append(cat)
        for i in order:
            if len(picked) >= k:
                break
            if i not in picked and s[i] > 0:
                picked.append(i)
        return [(self.passages[i], round(float(s[i]), 3)) for i in picked]


def build_index(cfg: Config) -> Retriever:
    generate_fleet_facts(cfg)
    passages = load_passages(cfg)
    d = cfg.processed_dir / "kb"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "passages.jsonl", "w") as fh:
        for p in passages:
            fh.write(json.dumps(asdict(p)) + "\n")
    return Retriever(passages)


def retrieval_eval(retriever: Retriever, incidents: list[dict], k: int = 6) -> dict:
    """For each incident: is a passage tagged with its fault type (besides the catalogue
    entry, which is always included) among the top k?"""
    hits, rows = 0, []
    for inc in incidents:
        res = retriever.search(inc["rag_query"], inc["fault_type"], k)
        tagged = [p.pid for p, _ in res if inc["fault_type"] in p.faults and p.kind != "catalogue"]
        rows.append({"incident_id": inc["incident_id"], "fault_type": inc["fault_type"], "hit": bool(tagged),
                     "top": [p.pid for p, _ in res]})
        hits += bool(tagged)
    return {"incidents": len(incidents), f"hit@{k}": round(hits / max(len(incidents), 1), 3), "rows": rows}
