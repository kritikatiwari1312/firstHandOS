"""Request bodies for the HTTP API."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class ClipSelectRequest(BaseModel):
    clip: str


class EvidencePropose(BaseModel):
    kind: Literal["visual", "witness", "unknown"] = "visual"
    label: str
    value: Optional[str] = None
    observation: Optional[str] = None
    unknown: bool = False
    source_timestamp_seconds: Optional[float] = None
    source_clip: Optional[str] = None
    source_frame_url: Optional[str] = None
    transcript: Optional[str] = None
    notes: Optional[str] = None
    source: Optional[dict[str, Any]] = None


class EvidenceReview(BaseModel):
    decision: Literal["approved", "rejected"]
    channel: str = "manual"


class DestinationRequest(BaseModel):
    facility_id: str


class PrepareRequest(BaseModel):
    eta_minutes: int
    idempotency_key: Optional[str] = None
    via: str = "manual"


class ApproveRequest(BaseModel):
    version: int
    phrase: Optional[str] = None
    idempotency_key: Optional[str] = None
    via: str = "manual"


class AckRequest(BaseModel):
    alert_version: int
    idempotency_key: Optional[str] = None


class BayRequest(BaseModel):
    status: Literal["ready", "open"] = "ready"
    note: Optional[str] = None


class AskRequest(BaseModel):
    message: str
    played_through_seconds: Optional[float] = None


class ActivateRequest(BaseModel):
    reason: str
    confidence: float = 0.8
    pre_roll_retained: bool = True


class UnitStateRequest(BaseModel):
    state: Literal["standby", "sensing", "activated", "capturing", "handover", "closed"]
    reason: Optional[str] = None


class ClockRequest(BaseModel):
    seconds: float = 90


class FollowupRequest(BaseModel):
    note: str = "Calling receiving bay"


class PanelRequest(BaseModel):
    panel: Literal["evidence", "handover", "memory", "history", "destination", "status"]
    reason: Optional[str] = None
    focus: Optional[dict[str, Any]] = None


class FrameIn(BaseModel):
    clip: str
    timestamp_seconds: float = 0.0
    image_base64: str = ""


class AgentRunRequest(BaseModel):
    message: str
    played_through_seconds: Optional[float] = None


class FootageTranscribeRequest(BaseModel):
    clip: Optional[str] = None
    start_seconds: float = 3.0
    end_seconds: float = 9.0
    noisy: bool = False
    kind: Optional[str] = "crew"


class IncidentSelectRequest(BaseModel):
    incident_id: str
