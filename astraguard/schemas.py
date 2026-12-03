from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

class Hypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cause: Literal["array_deployment", "attitude_misalignment", "payload_overload", "normal", "unknown"]
    supporting_evidence: list[str]
    contradicting_evidence: list[str]

class InvestigationPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    diagnosis: Literal["array_deployment", "attitude_misalignment", "payload_overload", "normal", "unknown"]
    summary: str
    hypotheses: list[Hypothesis] = Field(min_length=1, max_length=5)
    procedure_ids: list[str]
    actions: list[Literal["reduce_payload", "safe_sun_pointing"]] = Field(max_length=2)
    escalation_required: bool
    missing_evidence: list[str]

class CreateIncident(BaseModel):
    fault: Literal["normal", "array_deployment", "attitude_misalignment", "payload_overload", "eclipse", "ambiguous", "thermal_overheat", "thermal_cold_soak", "thermal_sensor_stuck", "voltage_sag", "voltage_overvoltage", "voltage_sensor_dropout"] = "array_deployment"
    seed: int = Field(default=42, ge=0, le=10000000)
    severity: float = Field(default=0.7, ge=0.2, le=0.95)
    noise: float = Field(default=1.0, ge=0, le=4)

class InvestigateRequest(BaseModel):
    mode: Literal["rules", "rag", "deepagents"] = "rules"

class DecisionRequest(BaseModel):
    plan_id: str
    state_version: int
    decision: Literal["approve", "reject"]
    operator: str = Field(min_length=1, max_length=80)

    @field_validator("operator")
    @classmethod
    def operator_not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Operator name cannot be blank")
        return value
