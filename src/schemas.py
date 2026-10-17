# src/schemas.py
from typing import Literal, Optional
from pydantic import BaseModel, Field

class Intake(BaseModel):
    hazard_type: Literal["flood", "fire", "earthquake", "storm", "other", "unknown"] = "unknown"
    needs: list[Literal["medical", "fire_rescue", "shelter", "food_water", "evacuation",
                        "infrastructure", "missing_person", "none"]] = []
    damage_severity: Literal["none", "mild", "severe", "unknown"] = "unknown"
    people_at_risk: Literal["none", "few", "many", "unknown"] = "unknown"
    visible_hazards: list[str] = []
    location_text: Optional[str] = None
    summary_fr: str = ""
    confidence: float = Field(0.5, ge=0, le=1)

class Verification(BaseModel):
    credibility: float = Field(0.5, ge=0, le=1)
    image_text_consistent: Optional[bool] = None
    flags: list[str] = []
    reasoning_fr: str = ""

class Action(BaseModel):
    step_fr: str
    source_id: str

class Protocol(BaseModel):
    actions: list[Action] = []
    no_protocol_found: bool = False

class Dispatch(BaseModel):
    reasoning_fr: str
    urgency: int = Field(ge=1, le=5)
    team: Literal["medical", "fire", "shelter", "logistics", "none"]
    needs_human_review: bool = False
    agreement: float = 1.0

class Rewrite(BaseModel):
    queries_en: list[str] = []
    hypothetical_passage: str = ""

class Grades(BaseModel):
    grades: list[Literal["correct", "ambiguous", "incorrect"]]

class Faith(BaseModel):
    supported: list[bool]