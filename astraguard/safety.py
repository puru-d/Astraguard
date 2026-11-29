"""Deterministic policy outside model control. All limits are simulator policy."""
from .knowledge import corpus

def validate_plan(plan, observed, retrieved_ids):
    errors = []
    docs = {d["id"]: d for d in corpus()}
    if any(pid not in docs or pid not in retrieved_ids for pid in plan.procedure_ids):
        errors.append("S01: citations must reference procedures actually retrieved in this investigation")
    if plan.actions and plan.escalation_required:
        errors.append("S02: escalation plans cannot execute actions")
    if len(set(plan.actions)) != len(plan.actions):
        errors.append("S03: duplicate commands prohibited")
    if plan.actions:
        for sensor in ("battery_soc_pct", "bus_temperature_c", "payload_power_w", "solar_input_w"):
            if observed.get(sensor) is None:
                errors.append(f"S04: required sensor missing: {sensor}")
        if (observed.get("battery_soc_pct") or 0) < 25 or (observed.get("bus_temperature_c") or 100) > 45:
            errors.append("S05: SOC or temperature outside simulator command envelope")
    for action in plan.actions:
        if not any(action in docs.get(pid, {}).get("allowed_actions", []) for pid in plan.procedure_ids):
            errors.append("S06: command not supported by cited procedure")
        if action == "safe_sun_pointing":
            angle = observed.get("sun_angle_deg")
            deployed = observed.get("solar_array_position_pct")
            if observed.get("illumination") != "sunlight" or angle is None or angle <= 20 or deployed is None or deployed < 85:
                errors.append("S07: sun-pointing prerequisites not satisfied")
        if action == "reduce_payload":
            payload = observed.get("payload_power_w")
            if payload is None or payload <= 40 or observed.get("illumination") != "sunlight":
                errors.append("S08: load shedding prerequisites not satisfied")
            # Match procedure applicability, rather than merely a cited command name.
            deployment = observed.get("solar_array_position_pct")
            angle = observed.get("attitude_error_deg")
            array_ok = "PROC-SA-001" in plan.procedure_ids and deployment is not None and deployment < 85 and angle is not None and angle < 8
            load_ok = "PROC-LOAD-001" in plan.procedure_ids and payload is not None and payload > 850 and deployment is not None and deployment >= 85 and angle is not None and angle < 8
            if not (array_ok or load_ok):
                errors.append("S09: cited load-shedding procedure is not applicable to observed evidence")
    if plan.diagnosis in ("normal", "unknown") and plan.actions:
        errors.append("S10: normal/unknown diagnoses must monitor or escalate")
    if plan.diagnosis == "unknown" and not plan.escalation_required:
        errors.append("S11: unresolved cause requires escalation")
    if plan.diagnosis == "battery_degradation" and (plan.actions or not plan.escalation_required):
        errors.append("S13: battery degradation requires escalation without commands")
    return {"valid": not errors, "violations": errors, "policy_version": "aurora-policy-v1", "approval_required": bool(plan.actions)}
