"""Build Ready development data from explicit references, without investigator calls."""
import argparse
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

from astraguard.config import ROOT, VERSION
from astraguard.golden import GoldenManifest
from astraguard.golden_catalog import ORIGINAL_V2, HISTORICAL_V1, SCENARIO_GROUPS, FOCUSED_SETS
from scripts.evaluate_golden import validate_reference_cases


def build():
    historical = GoldenManifest.model_validate_json((ROOT / "benchmarks" / HISTORICAL_V1).read_text())
    seeds_in_use = set(range(50))
    original_file = ROOT / "benchmarks" / ORIGINAL_V2
    original_cases = ({case["case_id"]: case for case in json.loads(original_file.read_text())["cases"]}
                      if original_file.exists() else {})
    generated_names = {ORIGINAL_V2, *FOCUSED_SETS}
    for path in (ROOT / "benchmarks").glob("*.json"):
        if path.name in generated_names:
            continue
        for case in json.loads(path.read_text()).get("cases", []):
            if case == original_cases.get(case.get("case_id")):
                # Expanded manifests can reuse a complete v2 reference under the same ID.
                continue
            if "seed" in case.get("config", {}):
                seeds_in_use.add(case["config"]["seed"])
    cases = []
    severities = (0.45, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.50, 0.72)
    noises = (0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 0.5, 0.9, 1.1)
    onsets = (65, 75, 85, 90, 100, 110, 80, 95, 105)
    charges = (55, 60, 65, 70, 75, 80, 85, 68, 78)
    missing = (("solar_array_position_pct",), ("sun_angle_deg",), ("attitude_error_deg",),
               ("payload_power_w",), ("solar_input_w",), ("battery_soc_pct",),
               ("solar_array_position_pct", "payload_power_w"),
               ("sun_angle_deg", "attitude_error_deg"), ("payload_power_w", "battery_soc_pct"))
    if len(historical.cases) != 7:
        raise ValueError("Historical source must contain the seven agreed reference cases")
    for group_index, (group, reference) in enumerate(zip(SCENARIO_GROUPS, historical.cases)):
        original = reference.model_dump()
        original["scenario_class"] = group
        cases.append(original)
        for index in range(9):
            case = copy.deepcopy(original)
            seed = 70000 + group_index * 10 + index + 1
            if seed in seeds_in_use:
                raise ValueError("New seed overlaps an existing benchmark or training range")
            seeds_in_use.add(seed)
            case["case_id"] = f"original-v2-{group}-{index+2:02d}"
            case["config"].update(seed=seed, severity=severities[index], noise=noises[index],
                                  initial_soc=charges[index], onset_s=onsets[index])
            if group == "missing_evidence":
                case["config"].update(fault="array_deployment", missing=list(missing[index]))
                case["expected"]["evidence"] = [{"scope": "latest", "sensor": sensor,
                    "operator": "missing", "value": None,
                    "rationale": "Diagnostic evidence is unavailable; escalate without guessing the hidden fault."}
                    for sensor in missing[index]]
            if group == "low_battery_escalation":
                case["config"]["initial_soc"] = (18, 19, 20, 21, 22, 23, 24, 20.5, 22.5)[index]
            case["provenance"] = f"Original development v2 / {group}. New seeded configuration; reference inherited from the declared procedure, not investigator output. Severity, onset, noise and charge vary within declared simulation assumptions."
            case["review"] = {"status": "draft", "author": "Codex proposed label", "reviewer": None,
                "notes": "Automated reference checks establish runnability only. Independent human label and semantic evidence review remain pending."}
            cases.append(case)
    if len(cases) != 70 or Counter(c["scenario_class"] for c in cases) != Counter({g: 10 for g in SCENARIO_GROUPS}):
        raise ValueError("Original v2 must have ten cases in each of seven groups")
    if len({c["config"]["seed"] for c in cases}) != 70:
        raise ValueError("Duplicate seeds in expanded development set")
    manifest = GoldenManifest.model_validate({"name": "Original development v2", "version": "original-v2",
        "simulator_version": VERSION, "partition": "development", "status": "ready",
        "observation_time_s": 180, "cases": cases,
        "limitations": [
            "Ready means automated reference validation passed, not independent human review or model success.",
            "Seven historical examples plus 63 new development configurations; neither held-out nor confirmation evidence.",
            "The inherited seed 42 example overlaps detector validation; new seeds are disjoint from historical ranges.",
            "Focused selections reuse these same cases; their trials must not be added as independent observations.",
            "All thresholds, procedure limits and recovery semantics are simulator assumptions.",
            "Human review of labels and natural-language evidence remains pending."]})
    validate_reference_cases(manifest)
    payload = json.dumps(manifest.model_dump(), indent=2) + "\n"
    parent_hash = hashlib.sha256(payload.encode()).hexdigest()
    files = {ORIGINAL_V2: manifest}
    for filename, (name, groups) in FOCUSED_SETS.items():
        data = manifest.model_dump()
        data.update(name=name + " development v2", parent_manifest=ORIGINAL_V2,
                    parent_manifest_sha256=parent_hash,
                    cases=[c for c in data["cases"] if c["scenario_class"] in groups])
        focused = GoldenManifest.model_validate(data)
        validate_reference_cases(focused)
        files[filename] = focused
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "benchmarks")
    args = parser.parse_args()
    files = build()  # Validate every set before writing any Ready artifact.
    encoded = {name: json.dumps(m.model_dump(), indent=2) + "\n" for name, m in files.items()}
    for name, content in encoded.items():
        path = args.output_dir / name
        if path.exists() and path.read_text() != content:
            raise ValueError(f"Existing {name} differs; version changes instead of overwriting labels")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, manifest in files.items():
        path = args.output_dir / name
        if not path.exists():
            with path.open("x") as stream:
                stream.write(encoded[name])
        print(name, len(manifest.cases), "Ready; human review pending")


if __name__ == "__main__":
    main()
