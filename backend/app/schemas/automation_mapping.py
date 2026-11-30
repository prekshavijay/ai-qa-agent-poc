"""Schemas for automation mapping discovery and confirmation."""

from datetime import datetime
from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class MappingStatus(str, Enum):
    MAPPED = "mapped"
    UNMAPPED = "unmapped"
    NEEDS_REVIEW = "needs_review"
    DISABLED = "disabled"


class AutomationFramework(str, Enum):
    PLAYWRIGHT = "playwright"
    PYTEST = "pytest"


class AutomationType(str, Enum):
    UI = "UI"
    API = "API"
    INTEGRATION = "integration"
    UNIT = "unit"


class AutomationClassification(str, Enum):
    AUTOMATED = "automated"
    MANUAL_ONLY = "manual_only"


class DiscoverMappingsRequest(BaseModel):
    story_id: str = Field(..., min_length=1, max_length=100)

    @field_validator("story_id")
    @classmethod
    def strip_story_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("story_id must not be empty")
        return cleaned


class CreateAutomationMappingRequest(BaseModel):
    story_id: str = Field(..., min_length=1, max_length=100)
    test_case_id: str = Field(..., min_length=1, max_length=64)
    framework: AutomationFramework
    script_path: str = Field(..., min_length=1, max_length=500)
    test_identifier: str = Field(..., min_length=1, max_length=500)
    mapping_status: MappingStatus = MappingStatus.MAPPED
    automation_type: AutomationType

    @field_validator("story_id", "test_case_id", "script_path", "test_identifier")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must not be empty")
        return cleaned

    @field_validator("mapping_status")
    @classmethod
    def create_status_allowed(cls, value: MappingStatus) -> MappingStatus:
        if value == MappingStatus.UNMAPPED:
            raise ValueError("Create a mapping with mapped, needs_review, or disabled")
        return value


class UpdateAutomationMappingRequest(BaseModel):
    framework: Optional[AutomationFramework] = None
    script_path: Optional[str] = Field(default=None, min_length=1, max_length=500)
    test_identifier: Optional[str] = Field(default=None, min_length=1, max_length=500)
    mapping_status: Optional[MappingStatus] = None
    automation_type: Optional[AutomationType] = None

    @field_validator("script_path", "test_identifier")
    @classmethod
    def strip_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must not be empty")
        return cleaned

    @field_validator("mapping_status")
    @classmethod
    def update_status_allowed(
        cls, value: Optional[MappingStatus]
    ) -> Optional[MappingStatus]:
        if value == MappingStatus.UNMAPPED:
            raise ValueError("Use disabled to retire a mapping, or delete it")
        return value


class AutomationMappingResponse(BaseModel):
    mapping_id: str
    story_id: str
    test_case_id: str
    approved_version_id: int
    approved_version_number: int
    framework: AutomationFramework
    script_path: str
    test_identifier: str
    mapping_status: MappingStatus
    automation_type: AutomationType
    automation_classification: AutomationClassification
    created_at: datetime
    updated_at: datetime


class DiscoveredScriptResponse(BaseModel):
    framework: AutomationFramework
    script_path: str
    test_identifier: str
    automation_type: AutomationType
    tags: List[str] = Field(default_factory=list)
    referenced_test_case_ids: List[str] = Field(default_factory=list)


class MappingSuggestionResponse(BaseModel):
    test_case_id: str
    approved_version_id: int
    approved_version_number: int
    title: str
    framework: AutomationFramework
    script_path: str
    test_identifier: str
    automation_type: AutomationType
    match_reason: str
    suggested_status: MappingStatus
    automation_classification: AutomationClassification


class ApprovedCaseMappingSummary(BaseModel):
    test_case_id: str
    title: str
    approved_version_id: int
    approved_version_number: int
    automation_classification: AutomationClassification
    mapping_status: MappingStatus
    mappings: List[AutomationMappingResponse]


class StoryAutomationMappingResponse(BaseModel):
    story_id: str
    approved_count: int
    automated_count: int
    manual_only_count: int
    needs_review_count: int
    disabled_count: int
    test_cases: List[ApprovedCaseMappingSummary]


class DiscoverMappingsResponse(BaseModel):
    story_id: str
    scanned_roots: List[str]
    discovered_scripts: List[DiscoveredScriptResponse]
    suggestions: List[MappingSuggestionResponse]
    test_cases: List[ApprovedCaseMappingSummary]
    note: str


class AutomationMappingHealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    module: Literal["automation_mapping"] = "automation_mapping"
    note: str
