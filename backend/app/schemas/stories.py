"""Schemas for stored user stories and their analysis versions."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel

from app.schemas.requirements import AnalysisStatus, RequirementAnalysisResponse


class StorySummaryResponse(BaseModel):
    story_id: str
    source: str = "manual"
    external_url: Optional[str] = None
    project_id: Optional[str] = None
    title: str
    latest_analysis_version: int
    latest_analysis_status: Optional[AnalysisStatus] = None
    requirement_count: int
    test_case_count: int
    updated_at: datetime


class StoryListResponse(BaseModel):
    stories: List[StorySummaryResponse]


class StoryAnalysisVersionSummary(BaseModel):
    version_number: int
    analysis_status: AnalysisStatus
    provider: str
    requirement_count: int
    created_at: datetime


class StoryDetailResponse(BaseModel):
    story_id: str
    source: str = "manual"
    external_url: Optional[str] = None
    project_id: Optional[str] = None
    title: str
    description: str
    acceptance_criteria: List[str]
    latest_analysis_version: int
    test_case_count: int
    created_at: datetime
    updated_at: datetime
    versions: List[StoryAnalysisVersionSummary]
    latest_analysis: Optional[RequirementAnalysisResponse] = None


class StoredAnalysisResponse(BaseModel):
    story_id: str
    version_number: int
    created_at: datetime
    title: str
    description: str
    acceptance_criteria: List[str]
    analysis: RequirementAnalysisResponse
