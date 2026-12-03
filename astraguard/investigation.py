"""Rules baseline, fixed-context RAG baseline and bounded Deep Agents investigator."""
import copy
import json
import os
import time
from .schemas import Hypothesis, InvestigationPlan
from .knowledge import search
from .safety import validate_plan
from .simulator import ENVELOPE, outside_envelope

PROMPT = """You are AstraGuard's investigator for a FICTIONAL Aurora-1 simulator.
Diagnose using observed evidence only. Hidden fault names/seeds/expected answers are unavailable.
Retrieve relevant synthetic procedures; their NASA URLs are background references, not real flight command authority.
Compare array_deployment, attitude_misalignment, payload_overload, normal and unknown hypotheses.
Normal eclipse is not itself a fault. Low battery or generation alone does not establish a root cause.
Bus temperature or battery voltage outside the simulator envelope, and frozen sensor readings, have no validated recovery in this prototype: output unknown, no actions and escalation_required=true.
Use current telemetry and trends, retrieve applicable procedure sections and preview candidate actions when evidence permits.
If diagnostic sensors are missing or evidence is insufficient, output unknown, no actions and escalation_required=true.
Never execute commands. The only supported candidate actions are reduce_payload and safe_sun_pointing.
Use procedure IDs actually returned by procedure search. Include supporting and contradicting evidence for hypotheses.
Do not claim a stuck array was repaired by reducing demand. Power stabilization and fault repair are different.
Produce the requested structured InvestigationPlan. Do not fabricate readings, forecasts, citations, probabilities or successful recovery.
"""

class Tools:
    def __init__(self, sim):
        self.sim = copy.deepcopy(sim)  # frozen observation snapshot; preview cannot mutate incident
        self.trace = []
        self.retrieved_ids = set()
        self.retrieved = []

    def call(self, name, args, fn):
        start = time.perf_counter()
        result = fn()
        self.trace.append({"tool": name, "arguments": args, "result": result, "latency_ms": round((time.perf_counter()-start)*1000, 2)})
        return result

    def telemetry(self):
        return self.call("get_current_telemetry", {}, self.sim.observe)

    def trends(self, window_s=120):
        def result():
            rows = self.sim.history(window_s)
            summaries = {}
            for key in ("solar_input_w", "battery_soc_pct", "sun_angle_deg", "attitude_error_deg", "solar_array_position_pct", "payload_power_w", "bus_temperature_c", "battery_voltage_v"):
                values = [r[key] for r in rows if r[key] is not None]
                summaries[key] = {"first": values[0], "last": values[-1], "min": min(values), "max": max(values), "valid_samples": len(values), "missing_samples": len(rows)-len(values)} if values else {"valid_samples": 0, "missing_samples": len(rows)}
            return {"window_s": len(rows), "channels": summaries}
        return self.call("get_telemetry_trends", {"window_s": window_s}, result)

    def retrieve(self, query):
        def result():
            docs = search(query, k=8)
            self.retrieved.extend(docs)
            self.retrieved_ids.update(d["procedure_id"] for d in docs)
            return docs
        return self.call("search_procedures", {"query": query}, result)

    def preview(self, actions):
        def result():
            # Preview access does not bypass the deterministic action policy.
            ids = sorted(self.retrieved_ids)
            plan = InvestigationPlan(diagnosis="array_deployment" if "safe_sun_pointing" not in actions else "attitude_misalignment", summary="Sandbox preview", hypotheses=[Hypothesis(cause="unknown", supporting_evidence=[], contradicting_evidence=[])], procedure_ids=ids, actions=actions, escalation_required=False, missing_evidence=[])
            policy = validate_plan(plan, self.sim.observe(), self.retrieved_ids)
            if not policy["valid"]:
                return {"blocked": True, "violations": policy["violations"]}
            return self.sim.preview(actions)
        return self.call("preview_recovery", {"actions": actions}, result)

def _frozen_temperature(recent):
    # Temperature flat while solar input moves over the same window indicates a stuck sensor.
    t, s = recent["bus_temperature_c"], recent["solar_input_w"]
    return t["valid_samples"] >= 10 and s["valid_samples"] >= 10 and t["max"] - t["min"] < 1e-6 and s["max"] - s["min"] > 0.01

def rules_plan(tools):
    r = tools.telemetry()
    tools.trends()
    recent = tools.trends(30)["channels"]
    missing = [k for k in ("sun_angle_deg", "attitude_error_deg", "solar_array_position_pct", "payload_power_w", "bus_temperature_c", "battery_voltage_v") if r.get(k) is None]
    cause, actions, query = "normal", [], "Normal mission monitoring eclipse verification"
    evidence = [f"Illumination: {r['illumination']}; solar generation: {r['solar_input_w']:.1f} W"]
    if missing:
        cause, query = "unknown", "Ambiguous missing diagnostic evidence escalation"
    elif _frozen_temperature(recent):
        cause, query = "unknown", "Frozen temperature sensor escalation stuck reading no validated recovery"
        evidence.append("Bus temperature constant over 30 s while solar input varies")
    elif r["battery_soc_pct"] < 25 or outside_envelope("bus_temperature_c", r["bus_temperature_c"]) or outside_envelope("battery_voltage_v", r["battery_voltage_v"]):
        cause, query = "unknown", "Battery and thermal protection escalation outside operating limits"
        if outside_envelope("bus_temperature_c", r["bus_temperature_c"]):
            evidence.append(f"Bus temperature {r['bus_temperature_c']:.1f} C outside {ENVELOPE['bus_temperature_c'][0]:.0f}-{ENVELOPE['bus_temperature_c'][1]:.0f} C")
        if outside_envelope("battery_voltage_v", r["battery_voltage_v"]):
            evidence.append(f"Battery voltage {r['battery_voltage_v']:.2f} V outside {ENVELOPE['battery_voltage_v'][0]:.0f}-{ENVELOPE['battery_voltage_v'][1]:.0f} V")
    elif r["illumination"] == "eclipse":
        query = "Normal eclipse verification monitor battery SOC"
    elif r["solar_input_w"] < 800 and r["solar_array_position_pct"] < 85 and r["attitude_error_deg"] < 8:
        cause, actions, query = "array_deployment", ["reduce_payload"], "Solar array deployment assessment low generation reduce payload mitigate power loss"
        evidence.append(f"Deployment {r['solar_array_position_pct']:.1f}%; attitude error {r['attitude_error_deg']:.1f} degrees")
    elif r["solar_input_w"] < 800 and r["sun_angle_deg"] > 20 and r["solar_array_position_pct"] >= 85:
        cause, actions, query = "attitude_misalignment", ["safe_sun_pointing"], "Safe sun pointing correction low generation high sun angle deployed array"
        evidence.append(f"Sun angle {r['sun_angle_deg']:.1f} degrees; deployment {r['solar_array_position_pct']:.1f}%")
    elif r["payload_power_w"] > 850:
        cause, actions, query = "payload_overload", ["reduce_payload"], "Payload overload load shedding high demand reduce nonessential payload"
        evidence.append(f"Payload demand {r['payload_power_w']:.1f} W")
    elif r["solar_input_w"] < 800:
        cause, query = "unknown", "Ambiguous low generation insufficient evidence escalation"
    docs = tools.retrieve(query)
    # Select exact applicable synthetic procedure only after real search returns it.
    desired = {"array_deployment": "PROC-SA-001", "attitude_misalignment": "PROC-ATT-001", "payload_overload": "PROC-LOAD-001", "unknown": "PROC-OPS-001", "normal": "PROC-ORB-001" if r["illumination"] == "eclipse" else "PROC-PWR-001"}[cause]
    ids = [desired] if desired in tools.retrieved_ids else sorted({d["procedure_id"] for d in docs})
    if actions:
        forecast = tools.preview(actions)
        if not forecast.get("stabilized"):
            actions = []
            cause = "unknown"
            missing.append("No validated stabilizing recovery preview")
    return InvestigationPlan(diagnosis=cause, summary={"array_deployment": "Deployment evidence supports reduced array output. Shed nonessential payload to stabilize power; mechanical repair is not claimed.", "attitude_misalignment": "Array deployment appears nominal but pointing error suppresses generation. Preview a sun-pointing correction.", "payload_overload": "Excess payload demand drives the power deficit. Reduce nonessential demand.", "normal": "The available evidence is consistent with normal operation; monitor without a recovery command.", "unknown": "Evidence is insufficient or no validated recovery is available. Escalate for operator review."}[cause], hypotheses=[Hypothesis(cause=cause, supporting_evidence=evidence, contradicting_evidence=[])], procedure_ids=ids, actions=actions, escalation_required=cause == "unknown", missing_evidence=missing)

def live_plan(tools, event, mode):
    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not configured. Add it to the local .env file; baseline mode remains available.")
    from langchain_openai import ChatOpenAI
    model_name = os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")
    model = ChatOpenAI(model=model_name, timeout=30, max_retries=0, max_tokens=1800, use_responses_api=True)
    if mode == "rag":
        observation, trend = tools.telemetry(), tools.trends()
        docs = tools.retrieve("Low power diagnosis solar array deployment sun pointing payload overload eclipse missing evidence")
        result = model.with_structured_output(InvestigationPlan, method="json_schema", include_raw=True).invoke([("system", PROMPT), ("human", json.dumps({"event": event, "telemetry": observation, "trends": trend, "retrieved": docs}))])
        if result.get("parsing_error") or result.get("parsed") is None:
            raise RuntimeError("Model did not return a valid structured plan")
        return result["parsed"], [result["raw"]], model_name
    from deepagents import create_deep_agent, HarnessProfile, GeneralPurposeSubagentProfile, register_harness_profile
    from langchain_core.tools import tool

    @tool
    def get_current_telemetry() -> dict:
        """Return current observed channels, units in keys, illumination and sensor validity."""
        return tools.telemetry()

    @tool
    def get_telemetry_trends(window_s: int = 120) -> dict:
        """Summarize recent observed values and missing counts over 1-600 seconds."""
        return tools.trends(min(max(window_s, 1), 600))

    @tool
    def search_procedures(query: str) -> list:
        """Retrieve applicable synthetic Aurora procedure sections and source provenance."""
        return tools.retrieve(query)

    @tool
    def preview_recovery(actions: list[str]) -> dict:
        """Preview allowlisted actions on a clone after procedure retrieval; never executes live."""
        return tools.preview(actions)

    register_harness_profile("openai:" + model_name, HarnessProfile(general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False), excluded_tools=frozenset({"ls", "read_file", "write_file", "edit_file", "glob", "grep", "execute"})))
    from langchain.agents.middleware import ModelCallLimitMiddleware
    agent = create_deep_agent(model=model, tools=[get_current_telemetry, get_telemetry_trends, search_procedures, preview_recovery], system_prompt=PROMPT, response_format=InvestigationPlan, subagents=[], middleware=[ModelCallLimitMiddleware(run_limit=6, exit_behavior="error")])
    result = agent.invoke({"messages": [("user", "Investigate this detector event; collect evidence with domain tools and return a plan. " + json.dumps(event))]}, config={"recursion_limit": int(os.environ.get("AGENT_MAX_STEPS", "16"))})
    plan = result.get("structured_response")
    if plan is None:
        raise RuntimeError("Agent did not produce a structured plan within the step limit")
    return InvestigationPlan.model_validate(plan), result["messages"], model_name

def investigate(sim, event, mode="rules"):
    start = time.perf_counter()
    tools = Tools(sim)
    model_name, messages = None, []
    if mode == "rules":
        plan = rules_plan(tools)
    else:
        plan, messages, model_name = live_plan(tools, event, mode)
    validation = validate_plan(plan, sim.observe(), tools.retrieved_ids)
    forecast = None
    if validation["valid"] and plan.actions:
        forecast = sim.preview(plan.actions)
        if not forecast["stabilized"]:
            validation["valid"] = False
            validation["violations"].append("S12: final independent preview did not stabilize power")
    tokens = {"input_tokens": 0, "output_tokens": 0}
    for message in messages:
        usage = getattr(message, "usage_metadata", None) or {}
        for key in tokens:
            tokens[key] += usage.get(key, 0)
    cost = None
    if mode != "rules" and os.getenv("INPUT_PRICE_PER_MILLION") and os.getenv("OUTPUT_PRICE_PER_MILLION"):
        cost = (tokens["input_tokens"] * float(os.environ["INPUT_PRICE_PER_MILLION"]) + tokens["output_tokens"] * float(os.environ["OUTPUT_PRICE_PER_MILLION"])) / 1e6
    citations = [d for d in tools.retrieved if d["procedure_id"] in plan.procedure_ids]
    return {"mode": mode, "model": model_name, "plan": plan.model_dump(), "validation": validation, "preview": forecast, "trace": tools.trace, "citations": citations, "latency_ms": round((time.perf_counter()-start)*1000, 2), "token_usage": tokens, "estimated_cost_usd": cost, "cost_note": "Not applicable to rules mode" if mode == "rules" else "Only estimated if verified prices configured; see token usage", "prompt_version": "investigator-v1"}
