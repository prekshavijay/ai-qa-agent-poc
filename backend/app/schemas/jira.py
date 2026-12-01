"""Schemas for importing user stories from Jira."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class JiraStatusResponse(BaseModel):
    configured: bool
    base_url: Optional[str] = None
    deployment: Optional[Literal["cloud", "data_center"]] = None
    acceptance_criteria_field: Optional[str] = None
    default_jql: str
    note: str


class JiraIssuePreview(BaseModel):
    key: str
    project_key: Optional[str] = None
    title: str
    description: str
    acceptance_criteria: List[str]
    criteria_source: Literal["field", "description", "none"]
    status: Optional[str] = None
    issue_type: Optional[str] = None
    url: str
    warnings: List[str] = Field(default_factory=list)
    already_imported: bool = False
    stored_version: int = 0


class JiraSearchResponse(BaseModel):
    jql: str
    issues: List[JiraIssuePreview]


class JiraImportRequest(BaseModel):
    issue_keys: List[str] = Field(..., min_length=1, max_length=25)


class JiraImportResult(BaseModel):
    issue_key: str
    status: Literal["imported", "unchanged", "failed"]
    analysis_version: Optional[int] = None
    title: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)
    error: Optional[str] = None


class JiraImportResponse(BaseModel):
    results: List[JiraImportResult]
