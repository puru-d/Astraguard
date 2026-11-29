"""Prepare distinct, stratified development candidates without running investigators."""
import argparse
import copy
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

from astraguard.config import ROOT, VERSION
from astraguard.golden import GoldenManifest
from astraguard.golden_catalog import COMPARISON_STAGE, EXPANDED, EXPANDED_GROUPS, EXPANDED_VIEWS, RULES_STAGE
from scripts.evaluate_golden import validate_reference_cases

MISSING = (("solar_array_position_pct",), ("sun_angle_deg",), ("attitude_error_deg",),
           ("payload_power_w",), ("solar_input_w",), ("battery_soc_pct",),
           ("solar_array_position_pct", "payload_power_w"), ("attitude_error_deg", "sun_angle_deg"))
COVERAGE = "golden_generation_v4_coverage.json"


def family(config):
    """Effective physical configuration, excluding seed and noise."""
    fault = config["fault"]
    capacity = config.get("battery_capacity_wh")
    if capacity is None:
        capacity = 750 if fault == "battery_degradation" else 1500
    severity = None if fault in ("normal", "eclipse", "battery_degradation") else config["severity"]
    onset = None if fault == "normal" else config["onset_s"]
    return fault, severity, onset, config["initial_soc"], capacity, tuple(sorted(set(config.get("missing") or [])))


def sample(rng, group, tier):
    soc_range, noise_range = {
        "routine": ((48, 88), (0.3, 1.2)),
        "boundary": ((25.6, 27.8), (0.05, 0.25)),
        "stress": ((35, 45), (1.45, 2.15)),
    }[tier]
    if group == "low_battery_escalation":
        soc_range = {"routine": (18, 23.8), "boundary": (23.9, 24.7), "stress": (12, 18)}[tier]
    severity_range = (0.43, 0.72)
    if group == "array_deployment":
        severity_range = {"routine": severity_range, "boundary": (0.41, 0.45), "stress": (0.72, 0.81)}[tier]
    elif group in ("attitude_misalignment", "payload_overload"):
        severity_range = {"routine": severity_range, "boundary": (0.2, 0.35), "stress": (0.8, 0.95)}[tier]
    onset_range = (114, 120) if tier == "boundary" and group in ("expected_eclipse", "battery_degradation") else (65, 110)
    settings = dict(severity=round(rng.uniform(*severity_range), 4), noise=round(rng.uniform(*noise_range), 3),
                    onset_s=rng.randint(*onset_range), initial_soc=round(rng.uniform(*soc_range), 3), missing=[])
    if group == "missing_evidence":
        settings.update(fault="array_deployment", missing=list(rng.choice(MISSING[6:] if tier == "stress" else MISSING[:6])))
    if group == "battery_degradation":
        capacity_range = {"routine": (550, 775), "boundary": (850, 935), "stress": (400, 600)}[tier]
        settings["battery_capacity_wh"] = rng.randint(*capacity_range)
    return settings


def build():
    base = GoldenManifest.model_validate_json((ROOT / "benchmarks/golden_development_v2.json").read_text())
    battery = GoldenManifest.model_validate_json((ROOT / "benchmarks/golden_battery_development_v1.json").read_text())
    cases = [c.model_dump() for c in base.cases]
    for c in battery.cases:
        d = c.model_dump()
        d["scenario_class"] = ("missing_evidence" if d["expected"]["diagnosis"] == "unknown" else
            "battery_degradation" if d["expected"]["diagnosis"] == "battery_degradation" else
            "expected_eclipse" if d["config"]["fault"] == "eclipse" else "normal_sunlight")
        cases.append(d)
    templates = {g: next(c for c in cases if c["scenario_class"] == g) for g in EXPANDED_GROUPS}
    used = set(range(50))
    fingerprints = set()
    outputs = {EXPANDED, RULES_STAGE, COMPARISON_STAGE, *EXPANDED_VIEWS}
    for path in sorted((ROOT / "benchmarks").glob("*.json")):
        if path.name in outputs:
            continue
        for c in json.loads(path.read_text()).get("cases", []):
            seed = c.get("config", {}).get("seed")
            if seed is not None:
                used.add(seed)
                fingerprints.add(family({"severity": 0.7, "onset_s": 90, "initial_soc": 78, **c["config"]}))
    attempts, selected = [], {"rules_only": [], "comparison": []}
    strata = Counter()
    rng = random.Random(4062026)
    next_seed = 240000
    for gi, group in enumerate(EXPANDED_GROUPS):
        for stage, count in (("rules_only", 50), ("comparison", 13 if gi < 4 else 12)):
            for i in range(count):
                tier = ("routine" if i < (30 if stage == "rules_only" else count - 6) else
                        "boundary" if i < (40 if stage == "rules_only" else count - 3) else "stress")
                # Deterministic candidate grid; selection uses reference preflight only.
                for attempt in range(80):
                    case = copy.deepcopy(templates[group])
                    while next_seed in used: next_seed += 1
                    seed = next_seed; next_seed += 1
                    cfg = case["config"]
                    cfg.update(sample(rng, group, tier), seed=seed)
                    if group == "missing_evidence":
                        case["expected"]["evidence"] = [{"scope":"latest","sensor":s,"operator":"missing","value":None,"rationale":"Diagnostic sensor is missing; escalate without guessing the hidden fault."} for s in cfg["missing"]]
                    fingerprint = family(cfg)
                    if fingerprint in fingerprints:
                        attempts.append({"group":group,"stage":stage,"tier":tier,"seed":seed,"reason":"duplicate effective configuration"})
                        continue
                    case.update(case_id=f"expanded-v4-{group}-{stage}-{i+1:03d}",scenario_class=group,
                        provenance=f"Deterministic stratified synthetic {stage} candidate; tier={tier}; reference derived from declared procedure, before investigator evaluation.",
                        review={"status":"draft","author":"Codex proposed label","reviewer":None,"notes":"Automated validation only; independent human label and semantic review pending."})
                    candidate = GoldenManifest.model_validate({"name":"candidate","version":"candidate","simulator_version":VERSION,"partition":"development","status":"ready","observation_time_s":180,"limitations":["Synthetic development candidate"],"cases":[case]})
                    try: validate_reference_cases(candidate)
                    except ValueError as error:
                        attempts.append({"group":group,"stage":stage,"tier":tier,"seed":seed,"reason":str(error).split(": ")[-1]})
                        continue
                    used.add(seed)
                    fingerprints.add(fingerprint)
                    selected[stage].append(candidate.cases[0].model_dump())
                    strata[stage, group, tier] += 1
                    break
                else: raise RuntimeError(f"Unable to validate {group}/{stage}/{tier}/{i}")
    combined = cases + selected["rules_only"] + selected["comparison"]
    assert len(cases)==82 and len(combined)==582 and len(selected["rules_only"])==400 and len(selected["comparison"])==100
    limitations=["Synthetic development cases; no independent human label review or confirmation claim.",
        "Focused sets and stages reuse combined cases; do not count them as independent cases.",
        "Inherited seed 42 overlaps detector validation; new seeds are disjoint from existing manifests."]
    def manifest(name, data, **parent):
        return GoldenManifest.model_validate({"name":name,"version":"all-v4","simulator_version":VERSION,
             "partition":"development","status":"ready","observation_time_s":180,"limitations":limitations,
             "cases":data, **parent})

    combined_manifest = manifest("All scenarios development · 582 cases", combined)
    validate_reference_cases(combined_manifest)
    parent_hash = hashlib.sha256(encode(combined_manifest.model_dump()).encode()).hexdigest()
    views = {
        RULES_STAGE: ("Rules stage · 400 new cases", selected["rules_only"]),
        COMPARISON_STAGE: ("Paired comparison · 100 new cases", selected["comparison"]),
        **{filename: (group.replace("_", " ").capitalize(), [c for c in combined if c["scenario_class"] == group])
           for filename, group in EXPANDED_VIEWS.items()},
    }
    result = {EXPANDED: combined_manifest.model_dump()}
    for filename, (name, rows) in views.items():
        result[filename] = manifest(name, rows, parent_manifest=EXPANDED,
                                    parent_manifest_sha256=parent_hash).model_dump()
    coverage={"candidate_rejections":attempts,"counts":{s:dict(Counter(c["scenario_class"] for c in rows)) for s,rows in selected.items()},
              "strata":[{"stage":s,"group":g,"tier":t,"count":n} for (s,g,t),n in strata.items()],
              "note":"Rejected candidates failed reference preflight or uniqueness; no detector or investigator output was used."}
    return result,coverage


def encode(data):
    return json.dumps(data, indent=2) + "\n"


def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--output-dir",type=Path,default=ROOT/"benchmarks")
    args=parser.parse_args()
    manifests, coverage = build()
    files = {name: encode(data) for name, data in {**manifests, COVERAGE: coverage}.items()}
    for name, content in files.items():
        path = args.output_dir / name
        if path.exists() and path.read_text() != content:
            raise ValueError(f"Existing {name} differs. Use a new manifest version.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = args.output_dir / name
        if not path.exists():
            with path.open("x") as stream:
                stream.write(content)
        print(name)


if __name__ == "__main__": main()
