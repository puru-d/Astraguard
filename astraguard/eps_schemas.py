"""EPS contracts: measured channels, evidence references and bounded demo actions."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from .schemas import DecisionRequest, InvestigateRequest

Cause = Literal['panel_open_circuit', 'panel_degradation', 'stuck_sensor',
    'battery_overcurrent_discharge', 'battery_overcurrent_charge', 'charge_path_fault',
    'battery_undervoltage', 'panel_over_temperature', 'battery_cold_charging',
    'battery_over_temperature', 'extended_eclipse', 'out_of_family', 'normal', 'unknown']
Action = Literal['derate_panel', 'reset_sensor', 'shed_loads', 'reduce_thermal_load',
                 'disable_heater', 'review_power_path']
EPS_ACTION_MAP = {'panel_open_circuit':'derate_panel', 'panel_degradation':'derate_panel',
    'stuck_sensor':'reset_sensor', 'battery_overcurrent_discharge':'shed_loads',
    'battery_undervoltage':'shed_loads', 'panel_over_temperature':'reduce_thermal_load',
    'battery_over_temperature':'disable_heater', 'charge_path_fault':'review_power_path'}

class EPSHypothesis(BaseModel):
    model_config = ConfigDict(extra='forbid')
    cause: Cause
    supporting_evidence: list[str]
    contradicting_evidence: list[str]

class EPSRecommendationBasis(BaseModel):
    model_config = ConfigDict(extra='forbid')
    procedure_id: str = Field(description='Exact retrieved team-authored SOP procedure_id.')
    chunk_id: str = Field(description='Exact retrieved and cited chunk_id belonging to that SOP.')
    explanation: str = Field(min_length=1, description='How this passage supports the proposed action, monitoring or escalation; distinguish interpretation from explicit instructions.')

class EPSPlan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    diagnosis: Cause
    summary: str
    hypotheses: list[EPSHypothesis] = Field(min_length=1, max_length=5)
    procedure_ids: list[str] = Field(description='Exact procedure_id values returned by retrieval, e.g. EPS-PANEL-OPEN-CIRCUIT. Never chunk IDs or detector event IDs.')
    evidence_ids: list[str] = Field(default_factory=list, description='Exact retrieved chunk_id values, e.g. EPS-PANEL-OPEN-CIRCUIT-C000 or NASA-SOA-2026-P0064-C001. Never EV00000 or free-text evidence.')
    actions: list[Action] = Field(default_factory=list, max_length=1)
    target_channel: str | None = None
    escalation_required: bool
    missing_evidence: list[str]
    recommendation_basis: list[EPSRecommendationBasis] = Field(default_factory=list, max_length=5,
        description='Explain the recommendation using at least one retrieved SOP and its cited chunk. Required for new reports, including monitoring and escalation. Default supports reading older saved plans.')

class AcknowledgeRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    plan_id: str = Field(min_length=1)
    state_version: int = Field(ge=1)
    reviewer: str = Field(min_length=1,max_length=80)

    @field_validator('reviewer')
    @classmethod
    def reviewer_not_blank(cls,value):
        value=value.strip()
        if not value:
            raise ValueError('Reviewer name cannot be blank')
        return value

class EPSCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source_id: str | None = None
    scenario: Literal['real', 'control', 'open_circuit', 'degradation', 'stuck_sensor',
        'panel_overheat', 'overcurrent_pulses', 'charge_path_fault', 'deep_discharge',
        'extended_eclipse', 'battery_temp_drift', 'current_gain_error',
        'partial_solar_eclipse', 'ambiguous'] = 'open_circuit'
    seed: int = Field(default=42, ge=0, le=10000000)
    initial_time_s: int = Field(default=1800, ge=60, le=12000)

class AdvanceRequest(BaseModel):
    seconds: int = Field(default=300, ge=1, le=1800)
    state_version: int = Field(ge=1)
