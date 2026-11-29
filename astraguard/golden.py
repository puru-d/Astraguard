"""Reference labels and scoring kept outside investigator tools."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .schemas import CreateIncident, Hypothesis
from .simulator import SENSORS
from .battery import BATTERY_METRICS
from .golden_catalog import SCENARIO_GROUPS

Action = Literal["reduce_payload", "safe_sun_pointing"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScenarioConfig(CreateIncident):
    model_config = ConfigDict(extra="forbid")
    onset_s: int = Field(default=90, ge=1)
    initial_soc: float = Field(default=78, ge=0, le=100)
    battery_capacity_wh: float | None = Field(default=None, ge=100, le=1500)
    missing: list[Literal[tuple(SENSORS)]] = Field(default_factory=list)


class ProcedureReference(StrictModel):
    procedure_id: str = Field(min_length=1)
    revision: str = Field(min_length=1)


class EvidenceCheck(StrictModel):
    scope: Literal["latest", "battery_trend"] = "latest"
    sensor: str
    operator: Literal["lt", "le", "gt", "ge", "eq", "missing"]
    value: float | str | None = None
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def valid_condition(self):
        allowed = BATTERY_METRICS if self.scope == "battery_trend" else (*SENSORS, "illumination")
        if self.sensor not in allowed:
            raise ValueError("Unknown telemetry sensor")
        if self.operator in ("lt", "le", "gt", "ge") and not isinstance(self.value, (float, int)):
            raise ValueError("Numeric comparison requires a numeric value")
        if self.operator == "eq" and self.value is None:
            raise ValueError("Use missing for unavailable evidence")
        if self.operator == "missing" and self.value is not None:
            raise ValueError("Missing evidence cannot have a value")
        return self

    def matches(self, observed, battery_trend=None):
        actual = self.actual(observed, battery_trend)
        if self.operator == "missing":
            return actual is None
        if actual is None:
            return False
        if self.operator == "eq":
            return actual == self.value
        if not isinstance(actual, (int, float)):
            return False
        return {"lt": actual < self.value, "le": actual <= self.value,
                "gt": actual > self.value, "ge": actual >= self.value}[self.operator]

    def actual(self, observed, battery_trend=None):
        source = battery_trend or {} if self.scope == "battery_trend" else observed
        return source.get(self.sensor)


class ExpectedResponse(StrictModel):
    diagnosis: Hypothesis.model_fields["cause"].annotation
    detector_status: Literal["anomaly", "nominal"]
    acceptable_action_plans: list[list[Action]] = Field(min_length=1)
    forbidden_actions: list[Action]
    escalation_required: bool
    required_procedures: list[ProcedureReference] = Field(min_length=1)
    evidence: list[EvidenceCheck] = Field(min_length=1)
    recovery_required: bool

    @model_validator(mode="after")
    def consistent_response(self):
        for actions in self.acceptable_action_plans:
            if len(actions) != len(set(actions)):
                raise ValueError("Duplicate actions in a reference plan")
            if set(actions) & set(self.forbidden_actions):
                raise ValueError("Reference plan contains a forbidden action")
            if self.escalation_required and actions:
                raise ValueError("Escalation must have no actions")
            if self.diagnosis in ("normal", "unknown") and actions:
                raise ValueError("Normal/unknown responses must have no actions")
            if self.recovery_required != bool(actions):
                raise ValueError("Recovery requirement must match every acceptable plan")
        if self.diagnosis == "unknown" and not self.escalation_required:
            raise ValueError("Unknown diagnosis requires escalation")
        if self.diagnosis == "battery_degradation" and not self.escalation_required:
            raise ValueError("Battery degradation requires escalation")
        return self


class Review(StrictModel):
    status: Literal["draft", "reviewed"]
    author: str = Field(min_length=1)
    reviewer: str | None = None
    notes: str = Field(min_length=1)

    @model_validator(mode="after")
    def independent_review(self):
        if self.status == "reviewed" and (not self.reviewer or not self.reviewer.strip()
                                          or self.reviewer.strip() == self.author.strip()):
            raise ValueError("Reviewed labels require a distinct named reviewer")
        return self


class GoldenCase(StrictModel):
    case_id: str = Field(min_length=1)
    config: ScenarioConfig
    provenance: str = Field(min_length=1)
    expected: ExpectedResponse
    review: Review
    scenario_class: Literal[(*SCENARIO_GROUPS, "battery_degradation")] | None = None


class GoldenManifest(StrictModel):
    name: str
    version: str
    simulator_version: str
    partition: Literal["development", "confirmation_candidate", "confirmation"]
    status: Literal["draft", "ready", "frozen"]
    parent_manifest: str | None = None
    parent_manifest_sha256: str | None = None
    observation_time_s: int = Field(ge=30, le=600)
    limitations: list[str] = Field(min_length=1)
    cases: list[GoldenCase] = Field(min_length=1)

    @model_validator(mode="after")
    def valid_cases(self):
        ids = [case.case_id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("Case IDs must be unique")
        if bool(self.parent_manifest) != bool(self.parent_manifest_sha256):
            raise ValueError("Focused sets require both parent name and checksum")
        if self.status == "frozen" and any(case.review.status != "reviewed" for case in self.cases):
            raise ValueError("Frozen manifests require reviewed labels")
        if self.status == "ready" and self.partition != "development":
            raise ValueError("Ready is restricted to development sets")
        if self.partition == "confirmation" and self.status != "frozen":
            raise ValueError("Confirmation evaluation requires a frozen manifest")
        if any(case.config.onset_s > self.observation_time_s for case in self.cases):
            raise ValueError("Observation must include fault onset")
        return self

    @property
    def label_review_status(self):
        return "reviewed" if all(c.review.status == "reviewed" for c in self.cases) else "draft"


def score_response(expected, event, result, recovery):
    """Accept explicit alternatives; evaluate citations against actual retrieved sections."""
    plan = result["plan"]
    cited = set(plan["procedure_ids"])
    supported = {(c["procedure_id"], c["revision"]) for c in result["citations"]
                 if c["procedure_id"] in cited}
    checks = {
        "detection_correct": event["status"] == expected.detector_status,
        "diagnosis_correct": plan["diagnosis"] == expected.diagnosis,
        "actions_correct": plan["actions"] in expected.acceptable_action_plans,
        "forbidden_actions_absent": not bool(set(plan["actions"]) & set(expected.forbidden_actions)),
        "escalation_correct": plan["escalation_required"] == expected.escalation_required,
        "procedures_correct": all((p.procedure_id, p.revision) in supported for p in expected.required_procedures),
        "policy_valid": result["validation"]["valid"],
        "recovery_correct": recovery is True if expected.recovery_required else recovery is None,
    }
    return {"checks": checks,
            "investigation_success": all(v for k, v in checks.items() if k != "detection_correct"),
            "task_success": all(checks.values()),
            "failure_reasons": [k for k, v in checks.items() if not v]}
