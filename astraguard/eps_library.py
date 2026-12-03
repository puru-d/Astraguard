"""Browse the EPS corpus and search operator-authored project procedures."""
from functools import lru_cache
from itertools import zip_longest
import re

from .config import ROOT
from .eps_knowledge import corpus, search
from .eps_knowledge_lexical import build_index, search_index

DIRECTORY = ROOT / "knowledge" / "procedures"
PROJECT_ID = re.compile(r"PROC-EPS-[A-Z]+-\d{3}")


@lru_cache(maxsize=1)
def project_procedures():
    procedures = {}
    for path in sorted(DIRECTORY.glob("PROC-EPS-*.md")):
        procedure_id = path.stem
        if not PROJECT_ID.fullmatch(procedure_id):
            continue
        heading, _, body = path.read_text(encoding="utf-8").partition("\n")
        title = heading.removeprefix(f"# {procedure_id}: ")
        if title == heading:
            raise ValueError(f"Invalid project procedure heading in {path.name}")
        _, _, revision_line = body.lstrip("\n").partition("Revision: ")
        tags = re.search(r"^<!-- faults: (.+) -->$", body, re.M)
        procedures[procedure_id] = {
            "id": procedure_id,
            "title": title,
            "kind": "project_procedure",
            "revision": revision_line.partition(".")[0],
            "text": re.sub(r"<!--.*?-->\n", "", body.strip(), flags=re.S),
            "source_url": f"/api/project-procedures/{procedure_id}",
            "allowed_actions": [],
            "fault_tags": tags[1].split(", ") if tags else [],
        }
    return procedures


@lru_cache(maxsize=1)
def project_index():
    return build_index([
        {**doc, "document_id": pid, "procedure_id": pid,
         "chunk_id": f"{pid}-C000", "page": None}
        for pid, doc in project_procedures().items()
    ])


def documents():
    return [*corpus(), *project_procedures().values()]


def search_with_project_procedures(query, method=None, *, allow_fallback=True):
    existing = search(query, method=method, allow_fallback=allow_fallback)
    if not query.strip() or not project_procedures():
        return existing
    metadata = {"retrieval_method": "lexical", "score_type": "reciprocal_rank_fusion"}
    if existing and existing[0].get("retrieval_method") == "lexical_fallback":
        metadata.update({key: existing[0][key] for key in
                         ("retrieval_method", "requested_retrieval_method", "fallback_reason")})
    added = [
        {**match, **metadata}
        for match in search_index(query, 3, project_index())
    ]
    # Alternate independently ranked results without comparing their scores.
    exact_match = added and added[0]["procedure_id"].lower() in query.lower()
    rankings = (added, existing) if exact_match else (existing, added)
    return [match for pair in zip_longest(*rankings) for match in pair if match][:6]
