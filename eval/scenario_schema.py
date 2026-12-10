from typing import Literal
from pydantic import BaseModel


class Scenario(BaseModel):
    """Schema for an independent incident evaluation scenario."""

    scenario_id: str
    prompt_family: Literal["symptom", "operational_report", "ambiguous_conflicting"]
    incident_description: str
    hidden_ground_truth: str
    fault_seed: dict
    expected_symptoms: list[str]
