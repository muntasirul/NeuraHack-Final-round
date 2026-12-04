from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class MetricsIngestRequest(BaseModel):
    rows: list[dict[str, Any]] = Field(default_factory=list)
    source: str = "api"


class CaseCreateRequest(BaseModel):
    dma_id: str
    wo_id: str | None = None
    pattern: str | None = None
    next_step: str | None = None
    rank_at_open: int | None = None
    notes: str | None = None


class CaseAssignRequest(BaseModel):
    crew_id: str
    note: str | None = None
    override_reason: str | None = None


class CaseTransitionRequest(BaseModel):
    note: str | None = None


class CaseCloseRequest(BaseModel):
    resolution_code: str
    note: str | None = None


class ChaosModelServiceRequest(BaseModel):
    down: bool


class ChaosRoleRequest(BaseModel):
    role: str
    disabled: bool


class ChaosDbRequest(BaseModel):
    fail: bool


class NlpPreviewRequest(BaseModel):
    text: str = Field(..., min_length=2, max_length=600)
    landmark: str | None = None
    dma_id_hint: str | None = None
    lat: float | None = None
    lon: float | None = None


class CitizenReportCreateRequest(BaseModel):
    text: str = Field(..., min_length=3, max_length=2000)
    channel: str = Field(default="app")
    language: str | None = Field(default=None)
    landmark: str | None = Field(default=None, max_length=200)
    dma_id_hint: str | None = Field(default=None)
    lat: float | None = Field(default=None)
    lon: float | None = Field(default=None)
