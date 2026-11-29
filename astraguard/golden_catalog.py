"""Server-owned golden selections; subset files share cases, not independent evidence."""
from .config import ROOT

ORIGINAL_V2 = "golden_development_v2.json"
HISTORICAL_V1 = "golden_development_v1.json"
EXPANDED = "golden_all_development_v4.json"
RULES_STAGE = "golden_stage_rules_400_v4.json"
COMPARISON_STAGE = "golden_stage_comparison_100_v4.json"
COMPARISON_STATUS = "paired_comparison_v4_status.json"
SCENARIO_GROUPS = ("array_deployment", "attitude_misalignment", "payload_overload", "normal_sunlight",
                   "expected_eclipse", "missing_evidence", "low_battery_escalation")
FOCUSED_SETS = {
    "golden_array_development_v2.json": ("Array deployment", ("array_deployment",)),
    "golden_attitude_development_v2.json": ("Attitude", ("attitude_misalignment",)),
    "golden_payload_development_v2.json": ("Payload overload", ("payload_overload",)),
    "golden_normal_eclipse_development_v2.json": ("Normal and eclipse", ("normal_sunlight", "expected_eclipse")),
    "golden_escalation_development_v2.json": ("Missing evidence and escalation", ("missing_evidence", "low_battery_escalation")),
}
SELECTION_NAMES = {ORIGINAL_V2: "Original development · 70 cases", **{k: v[0] for k, v in FOCUSED_SETS.items()},
                   "golden_battery_development_v1.json": "Battery development",
                   HISTORICAL_V1: "Original v1 · historical"}


EXPANDED_GROUPS = (*SCENARIO_GROUPS[:3], "battery_degradation", *SCENARIO_GROUPS[3:])
EXPANDED_VIEWS = {f"golden_{group}_development_v4.json": group for group in EXPANDED_GROUPS}
SELECTION_NAMES = {
    EXPANDED: "All scenarios development · 582 cases",
    RULES_STAGE: "Rules stage · 400 new cases",
    COMPARISON_STAGE: "Paired comparison · 100 new cases",
    **{name: group.replace("_", " ").capitalize() + " · expanded" for name, group in EXPANDED_VIEWS.items()},
    **SELECTION_NAMES,
}


def default_manifest():
    for name in (EXPANDED, ORIGINAL_V2, HISTORICAL_V1):
        path = ROOT / "benchmarks" / name
        if path.exists():
            return path
    return path
