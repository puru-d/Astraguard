"""Application state machine. Approval, replay protection and execution live here."""
from dataclasses import asdict
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4
from .simulator import Scenario, Simulator
from .detection import detect
from .investigation import investigate
from .safety import validate_plan
from .schemas import InvestigationPlan, DecisionRequest
from .store import Store

class Conflict(ValueError):
    pass

class IncidentService:
    def __init__(self, store=None):
        self.store = store or Store()
        self.lock = RLock()

    def restore(self, record):
        sim = Simulator(Scenario(**record["scenario"]))
        for command in record["executions"]:
            sim.step(command["at_s"] - sim.t)
            sim.apply(command["actions"])
        sim.step(record["time_s"] - sim.t)
        return sim

    def public(self, record):
        sim = self.restore(record)
        # One detector pass over the whole telemetry window, so point_flags align with the chart's time axis.
        telemetry = sim.history(600)
        return {k: v for k, v in record.items() if k != "scenario"} | {"fault": record["scenario"]["fault"], "onset_s": record["scenario"]["onset_s"], "telemetry": telemetry, "current": sim.observe(), "event": detect(telemetry)}

    def create(self, config):
        with self.lock:
            scenario = Scenario(**config)
            record = {"id": uuid4().hex[:12], "scenario": asdict(scenario), "created_utc": datetime.now(timezone.utc).isoformat(), "time_s": 180, "state_version": 1, "status": "detected", "investigation": None, "executions": [], "approval": None, "outcome": None}
            self.store.save(record)
            self.store.audit(record["id"], {"type": "created", "state_version": 1})
            return self.public(record)

    def investigate(self, incident_id, mode):
        # Do not hold the execution lock across a model call. Commit via optimistic checks.
        with self.lock:
            record = self.store.get(incident_id)
            if record["status"] in ("executing", "recovered", "not_stabilized", "rejected"):
                raise Conflict("Create another incident to investigate a completed or rejected case")
            version, old_plan = record["state_version"], (record.get("investigation") or {}).get("plan_id")
            sim = self.restore(record)
        result = investigate(sim, detect(sim.history(120)), mode)
        with self.lock:
            latest = self.store.get(incident_id)
            if latest["state_version"] != version or (latest.get("investigation") or {}).get("plan_id") != old_plan:
                raise Conflict("Incident changed while investigation was running; result discarded")
            result["plan_id"] = uuid4().hex
            result["state_version"] = version
            latest["investigation"] = result
            plan = result["plan"]
            latest["status"] = "blocked" if not result["validation"]["valid"] else "escalated" if plan["escalation_required"] else "awaiting_approval" if plan["actions"] else "monitoring"
            self.store.save(latest)
            self.store.audit(incident_id, {"type": "investigated", "mode": mode, "plan_id": result["plan_id"], "status": latest["status"]})
            return self.public(latest)

    def decide(self, incident_id, decision):
        decision = DecisionRequest.model_validate(decision).model_dump()
        with self.lock:
            record = self.store.get(incident_id)
            result = record.get("investigation")
            if record["status"] != "awaiting_approval" or not result:
                raise Conflict("No executable plan awaiting operator approval")
            if decision["plan_id"] != result["plan_id"] or decision["state_version"] != record["state_version"]:
                raise Conflict("Stale plan or state version")
            record["approval"] = {**decision, "at_utc": datetime.now(timezone.utc).isoformat()}
            if decision["decision"] == "reject":
                record["status"] = "rejected"
            else:
                sim = self.restore(record)
                plan = InvestigationPlan.model_validate(result["plan"])
                retrieved = {c["procedure_id"] for c in result["citations"]}
                validation = validate_plan(plan, sim.observe(), retrieved)
                if not validation["valid"] or not result["validation"]["valid"]:
                    raise Conflict("Plan failed independent execution-time validation")
                preview = sim.preview(plan.actions)
                if not preview["stabilized"]:
                    raise Conflict("Plan failed independent execution-time preview")
                # Commit audit intent before application; all state reconstructed on each read.
                self.store.audit(incident_id, {"type": "approved", "operator": decision["operator"], "plan_id": result["plan_id"]})
                record["executions"].append({"at_s": sim.t, "actions": plan.actions, "plan_id": result["plan_id"]})
                sim.apply(plan.actions)
                sim.step(180)
                record["time_s"] = sim.t
                record["state_version"] += 1
                # Score actual resulting state with same sustained criterion (not model prose).
                observed = sim.history(30)
                stable = all(r["payload_power_w"] is not None and r["battery_soc_pct"] >= 25 and r["solar_input_w"] - 300 - r["payload_power_w"] >= -25 for r in observed)
                record["status"] = "recovered" if stable else "not_stabilized"
                record["outcome"] = {"stabilized": stable, "fault_repair_claimed": False, "meaning": "Power stabilization; mechanical repair not established", "verified_window_s": 30, "at_s": sim.t}
            self.store.save(record)
            self.store.audit(incident_id, {"type": "operator_decision", "decision": decision, "status": record["status"]})
            return self.public(record)
