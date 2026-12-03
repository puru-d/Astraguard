"""ESA Mission 1 replay: published detector timeline, retrieved references, human review.

Replay only. Channels are anonymized in the ESA data, so nothing here is sent to a spacecraft.
"""
import json
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4
from .config import ROOT, RUNTIME_DIR
from .knowledge import search_references
from .schemas import DecisionRequest
from .service import Conflict
from .store import Store

SCENARIO_DIR = ROOT / "esa/mission1/scenarios"
# Threshold chosen on the 2010-2011 validation years of the clean chronological model (see scripts/train_esa_chronological.py).
THRESHOLD = json.loads((ROOT / "reports/esa_chronological_model.json").read_text())["chosen_threshold"]

def scenario_index():
    return json.loads((SCENARIO_DIR / "index.json").read_text())

def load_scenario(scenario_id):
    # Only IDs listed in index.json are read, so the path is never built from raw input.
    if scenario_id not in {item["id"] for item in scenario_index()}:
        raise KeyError(scenario_id)
    return json.loads((SCENARIO_DIR / f"{scenario_id}.json").read_text())

def _minute(stamp):
    return datetime.fromisoformat(stamp).replace(second=0, microsecond=0)

def detect(scenario):
    stamps, probs, labels = scenario["timestamps"], scenario["probability"], scenario["label"]
    flags = [p >= THRESHOLD for p in probs]
    flagged = [t for t, f in zip(stamps, flags) if f]
    agree = sum(f == (lab != 0) for f, lab in zip(flags, labels))
    lead = 0
    if flagged and scenario["event_start"]:
        gap = _minute(scenario["event_start"]) - _minute(flagged[0])
        lead = max(0, int(gap.total_seconds() // 60))
    return {
        "threshold": THRESHOLD,
        "window": {"start": stamps[0], "end": stamps[-1], "minutes": len(stamps)},
        "flagged_minutes": len(flagged),
        "first_flag": flagged[0] if flagged else None,
        "last_flag": flagged[-1] if flagged else None,
        "lead_minutes": lead,
        "labeled_anomalous_minutes": sum(lab != 0 for lab in labels),
        "minute_agreement": round(agree / len(stamps), 4),
        "event_start": scenario["event_start"],
        "event_end": scenario["event_end"],
        "matches_published_predicted": all((p == 1) == f for p, f in zip(scenario["predicted"], flags)),
        "flags": [int(f) for f in flags],
    }

def build_review(scenario, detection):
    if detection["flagged_minutes"] == 0:
        return None
    query = f"{scenario['title']} spacecraft telemetry anomaly detection operations"
    steps = [
        f"Check the mission operations log for {detection['first_flag']} to {detection['last_flag']} UTC, the flagged span, for a matching event.",
    ]
    if detection["lead_minutes"] > 0:
        steps.append(
            f"The first alarm is {detection['lead_minutes']} minutes before the labelled event start ({detection['event_start'][:16]}). "
            "Confirm whether the label or the detector timing is off before counting this as a miss or a false alarm."
        )
    steps.append("Channel names are anonymized in the public ESA data, so the affected subsystem cannot be read from this replay. Identify it from mission-internal channel documentation.")
    steps.append("Decide whether to accept this as a real anomaly for follow-up, or reject it as a false alarm and record the reason. Nothing is sent to the spacecraft.")
    return {
        "plan_id": uuid4().hex,
        "summary": f"Alarm on {detection['flagged_minutes']} of {detection['window']['minutes']} minutes, first at {detection['first_flag'][:16]} UTC. Labelled event: {detection['event_start'][:16]} to {detection['event_end'][:16]} UTC.",
        "review_steps": steps,
        "citations": search_references(query),
    }

class EsaReplayService:
    def __init__(self, store=None):
        RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        self.store = store or Store(RUNTIME_DIR / "esa_replays.sqlite")
        self.lock = RLock()

    def create(self, scenario_id):
        scenario = load_scenario(scenario_id)
        detection = detect(scenario)
        review = build_review(scenario, detection)
        record = {
            "id": uuid4().hex[:12],
            "scenario_id": scenario_id,
            "title": scenario["title"],
            "kind": scenario["kind"],
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "state_version": 1,
            "status": "awaiting_review" if review else "nominal",
            "detection": detection,
            "review": review,
            "decision": None,
        }
        with self.lock:
            self.store.save(record)
            self.store.audit(record["id"], {"type": "created", "status": record["status"]})
        return record

    def get(self, replay_id):
        return self.store.get(replay_id)

    def decide(self, replay_id, decision):
        decision = DecisionRequest.model_validate(decision).model_dump()
        with self.lock:
            record = self.store.get(replay_id)
            review = record.get("review")
            if record["status"] != "awaiting_review" or not review:
                raise Conflict("No review awaiting operator decision")
            if decision["plan_id"] != review["plan_id"] or decision["state_version"] != record["state_version"]:
                raise Conflict("Stale plan or state version")
            record["decision"] = {**decision, "at_utc": datetime.now(timezone.utc).isoformat()}
            record["status"] = "review_approved" if decision["decision"] == "approve" else "review_rejected"
            record["state_version"] += 1
            self.store.save(record)
            self.store.audit(replay_id, {"type": "operator_decision", "decision": decision, "status": record["status"]})
            return record
