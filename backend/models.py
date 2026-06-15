"""
LUMEN Pydantic Models
======================
Request/response schemas for the LUMEN API. These define the data contracts
between the frontend and backend, ensuring type safety and validation.
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


# ── Assessment Request ──
# Sent by the frontend when the CHW completes the capture flow and
# wants the model to analyze all collected data.

class AssessmentRequest(BaseModel):
    """
    Consolidated assessment request containing all captured data from
    the guided assessment flow: images, spoken intake, respiratory data,
    and metadata.
    """
    language: str = Field(default="en", description="ISO language code for response")
    intake_text: str = Field(default="", description="Transcribed CHW speech or typed intake")

    # Edge–cloud routing & longitudinal memory
    patient_id: Optional[str] = Field(default=None, description="Stable patient id for cross-visit memory")
    privacy_sensitive: bool = Field(default=False, description="Force on-device (local) reasoning; never call the cloud")
    respiratory_rate: Optional[int] = Field(default=None, description="Breaths/min from tap-to-count")
    respiratory_confidence: Optional[str] = Field(default=None, description="high/moderate/low")
    breaths_counted: Optional[int] = Field(default=None, description="Number of taps recorded")
    
    # Base64-encoded JPEG images captured during the guided flow
    image_face: Optional[str] = Field(default=None, description="Face photograph (base64)")
    image_eyes: Optional[str] = Field(default=None, description="Eye close-up (base64)")
    image_chest: Optional[str] = Field(default=None, description="Chest/abdomen (base64)")
    image_umbilicus: Optional[str] = Field(default=None, description="Umbilical stump close-up (base64)")
    image_body: Optional[str] = Field(default=None, description="Full body with reference object (base64)")
    image_foot: Optional[str] = Field(default=None, description="Foot sole for gestational age (base64)")
    image_placenta: Optional[str] = Field(default=None, description="Placenta inspection (base64)")
    
    # Audio data
    audio_clip: Optional[str] = Field(default=None, description="Base64-encoded audio for cry/sound analysis")

    # Video frames for respiratory analysis
    video_frames: list[str] = Field(default_factory=list, description="Base64 JPEG frames from respiratory video")

    # Patient metadata (entered during intake or spoken)
    patient_age_days: Optional[int] = Field(default=None, description="Age in days")
    patient_sex: Optional[str] = Field(default=None, description="male/female")
    patient_weight_kg: Optional[float] = Field(default=None, description="Weight in kg if known")
    birth_setting: Optional[str] = Field(default=None, description="facility/home")


# ── Assessment Result ──
# Returned by the backend after the model completes its analysis.

class Finding(BaseModel):
    """A single clinical finding from the assessment."""
    category: str = Field(description="visual/audio/reported")
    sign: str = Field(description="Name of the danger sign")
    present: bool
    severity: Optional[str] = Field(default=None, description="mild/moderate/severe")
    details: Optional[str] = Field(default=None)


class ToolOutput(BaseModel):
    """Result from a deterministic clinical tool execution."""
    tool_name: str
    input_args: dict
    result: dict


class AssessmentResult(BaseModel):
    """Complete assessment result with reasoning, findings, and actions."""
    assessment_id: str
    reasoning_text: str = Field(description="Full model reasoning (visible to judges)")
    findings: list[Finding] = Field(default_factory=list)
    classification: str = Field(description="IMNCI classification")
    severity: str = Field(description="urgent_referral / treatment / home_care")
    actions: list[str] = Field(default_factory=list)
    tool_outputs: list[ToolOutput] = Field(default_factory=list)
    raw_response: str = Field(description="Complete model response text")


# ── Encounter Record ──
# Persisted to disk after each completed assessment.

class EncounterRecord(BaseModel):
    """
    Complete record of a single assessment encounter. Saved as JSON to
    Program/data/encounters/<encounter_id>/record.json for offline persistence.
    """
    encounter_id: str
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    language: str = "en"
    patient_id: Optional[str] = Field(default=None, description="Stable patient id for cross-visit memory")
    served_by: Optional[str] = Field(default=None, description="Which provider served this encounter (cloud/local)")

    # Patient info
    patient_age_days: Optional[int] = None
    patient_sex: Optional[str] = None
    patient_weight_kg: Optional[float] = None
    birth_setting: Optional[str] = None
    
    # Assessment data
    intake_text: str = ""
    respiratory_rate: Optional[int] = None
    captured_images: list[str] = Field(default_factory=list, description="List of image filenames")
    
    # Results
    reasoning_text: str = ""
    classification: str = ""
    severity: str = ""
    actions: list[str] = Field(default_factory=list)
    tool_outputs: list[dict] = Field(default_factory=list)
    
    # Follow-up
    followup_date: Optional[str] = None
    notes: str = ""


# Training Mode

class TrainingOption(BaseModel):
    """A single selectable answer option for a training case."""
    id: str
    label: dict[str, str]


class TrainingCasePublic(BaseModel):
    """
    Training case payload sent to the browser.
    Answer keys are never included in this public shape.
    """
    id: str
    type: str
    title: dict[str, str]
    prompt: dict[str, str]
    asset_id: Optional[str] = None
    options: list[TrainingOption]


class TrainingModule(BaseModel):
    """A CHW training module made of deterministic graded cases."""
    id: str
    title: dict[str, str]
    description: dict[str, str]
    icon: str = "school"
    cases: list[TrainingCasePublic] = Field(default_factory=list)


class TrainingAttempt(BaseModel):
    """Learner answer submitted for deterministic grading."""
    module_id: str
    case_id: str
    selected_option_id: Optional[str] = None
    selected_option_ids: list[str] = Field(default_factory=list)
    free_text: str = ""
    language: str = "en"


class TrainingCoachRequest(TrainingAttempt):
    """Request for optional Gemma coaching after grading."""
    pass


class TrainingResult(BaseModel):
    """Deterministic grading result returned after a training attempt."""
    module_id: str
    case_id: str
    correct: bool
    score: int
    selected_option_ids: list[str]
    correct_option_ids: list[str]
    selected_labels: list[dict[str, str]] = Field(default_factory=list)
    correct_labels: list[dict[str, str]] = Field(default_factory=list)
    classification: str = ""
    rationale: dict[str, str] = Field(default_factory=dict)
    missed_signs: list[dict[str, str]] = Field(default_factory=list)
    action: dict[str, str] = Field(default_factory=dict)
    memory_cue: dict[str, str] = Field(default_factory=dict)
    annotations: list[dict] = Field(default_factory=list)


class TrainingProgressSummary(BaseModel):
    """Aggregated training progress across all modules."""
    total_cases: int
    attempted_cases: int
    correct_cases: int
    average_best_score: float
    module_stats: list[dict] = Field(default_factory=list)
    recommended: Optional[dict] = None
    recent_attempts: list[dict] = Field(default_factory=list)
