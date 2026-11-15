"""Author explicit synthetic procedures; NASA pages are background, not command authority."""
import json
from astraguard.config import ROOT

POWER = "https://www.nasa.gov/smallsat-institute/sst-soa/power-subsystems/"
ATT = "https://www.nasa.gov/smallsat-institute/sst-soa/guidance-navigation-and-control/"

def main():
    definitions = [
        ("PROC-PWR-001", "Low power investigation", "Low generation or battery discharge", "Check illumination first. Compare solar generation against base plus payload demand. Query attitude and deployment evidence; a low power reading alone does not identify the fault.", [], "Do not execute a recovery action from an alert alone. Escalate if required diagnostic evidence is missing.", POWER),
        ("PROC-ORB-001", "Normal eclipse verification", "Reported eclipse and reduced solar power", "Confirm eclipse context and battery state. In an expected eclipse, low generation alone is nominal; monitor SOC and reassess after sunlight returns.", [], "Escalate if SOC below 25 percent or eclipse duration exceeds the declared scenario duration. Never command sun pointing merely to compensate for absence of illumination.", POWER),
        ("PROC-SA-001", "Solar array deployment assessment", "Low solar generation in sunlight with deployment under 85 percent and attitude error under 8 degrees", "Confirm valid deployment and attitude sensors. Check generation deficit and battery trend. A persistent deployment reduction with nominal attitude supports a deployment fault.", ["reduce_payload"], "For this simulator, reduce nonessential payload to 40 W to mitigate power loss. Do not retry deployment: no mechanical redeployment command is supported. Report stabilization rather than repair. Abort if SOC below 25 percent or temperature above 45 C.", POWER),
        ("PROC-ATT-001", "Safe sun pointing correction", "Low generation in sunlight, sun angle above 20 degrees, deployment at least 85 percent, valid attitude data", "Confirm that the array is deployed and the attitude signal is valid. Compare angle trend with generation. Preview a sun pointing correction before requesting operator approval.", ["safe_sun_pointing"], "Only in sunlight with SOC >=25 percent and temperature <=45 C. The simulator exponentially returns angle toward 2 degrees with a 12-second time constant. Do not execute with missing attitude or deployment evidence. Abort if preview fails stabilization.", ATT),
        ("PROC-LOAD-001", "Payload overload load shedding", "Payload demand above 850 W and negative power balance with otherwise nominal attitude and deployment", "Compare total demand (300 W base + payload) with solar generation. Query attitude and deployment to distinguish excess demand from generation loss.", ["reduce_payload"], "Only nonessential payload can be reduced, to 40 W in this simulator. Preserve the fixed 300 W base load. Require valid payload, SOC and temperature measurements; SOC >=25 percent, temperature <=45 C. Preview must stabilize power before approval.", POWER),
        ("PROC-BAT-001", "Battery protection and escalation", "Low battery SOC or continuing discharge", "Check SOC trend, power balance and sensor validity. A low SOC is a symptom, not proof of battery failure. This version has no battery-fault diagnosis.", [], "SOC below 25 percent blocks automated recovery recommendations in this prototype and requires operator escalation. Limits are simulator policy, not NASA flight limits.", POWER),
        ("PROC-VERIFY-001", "Post action recovery verification", "An approved action has completed", "Monitor all final 30 seconds of a 180-second forecast or execution. Require SOC >=25 percent and generation minus total demand >=-25 W, with the relevant power sensors present.", [], "If criteria fail, report not stabilized and escalate. Distinguish mitigation from mechanical repair. Approval never changes the fault by itself.", POWER),
        ("PROC-OPS-001", "Ambiguous evidence escalation", "Missing, contradictory or insufficient diagnostic evidence", "Identify which sensors are missing and list unresolved hypotheses. Request valid deployment, attitude, payload and illumination evidence as relevant. Avoid a forced root-cause claim.", [], "No executable actions when evidence is insufficient. Ask the simulated operator to review. Abstention is a legitimate outcome.", ATT),
    ]
    items = []
    for pid, title, trigger, checks, actions, constraints, source in definitions:
        item = {"id": pid, "revision": "1", "title": title, "kind": "synthetic_aurora_procedure", "trigger": trigger, "diagnostic_checks": checks, "allowed_actions": actions, "constraints": constraints, "source_url": source, "provenance_note": "Team-authored simulator procedure. NASA reference supports general engineering context only; all command semantics and limits are simulator assumptions."}
        items.append(item)
        content = f"# {pid}: {title}\n\nRevision: 1. Synthetic Aurora-1 procedure.\n\n## Applicability\n{trigger}\n\n## Diagnostic checks\n{checks}\n\n## Allowed actions\n{', '.join(actions) or 'Monitor or escalate; no command.'}\n\n## Constraints and verification\n{constraints}\n\n## Provenance\n{item['provenance_note']}\n\nBackground reference: {source}\n"
        (ROOT / "knowledge/procedures" / (pid + ".md")).write_text(content)
    (ROOT / "knowledge/procedures.json").write_text(json.dumps(items, indent=2))
    print(f"Authored {len(items)} synthetic procedures with source provenance.")

if __name__ == "__main__":
    main()
