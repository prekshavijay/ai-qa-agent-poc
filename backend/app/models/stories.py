"""ORM models for stored user stories and their versioned requirement analyses."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.base import TimestampMixin


class StoryRecord(Base, TimestampMixin):
    """Current text of a user story. Every analysis is kept in StoryAnalysis."""

    __tablename__ = "stories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    story_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    project_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    acceptance_criteria: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    latest_analysis_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Where the story came from: "manual" (typed in) or "jira" (imported).
    source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="manual", server_default="manual"
    )
    external_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    analyses: Mapped[List["StoryAnalysis"]] = relationship(
        back_populates="story",
        cascade="all, delete-orphan",
        order_by="StoryAnalysis.version_number",
    )
    refinements: Mapped[List["StoryRefinement"]] = relationship(
        cascade="all, delete-orphan",
        order_by="StoryRefinement.id",
    )


class StoryAnalysis(Base):
    """One immutable requirement analysis of a story, numbered per story."""

    __tablename__ = "story_analyses"
    __table_args__ = (
        UniqueConstraint(
            "story_record_id", "version_number", name="uq_story_analyses_story_version"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    story_record_id: Mapped[int] = mapped_column(
        ForeignKey("stories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    # The story text exactly as it was analyzed.
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    acceptance_criteria: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    analysis_status: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(100), nullable=False)
    # Full RequirementAnalysisResponse, so the API can return it unchanged.
    result: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    # Hash of input + result; an identical re-analysis reuses this version.
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    story: Mapped[StoryRecord] = relationship(back_populates="analyses")
    requirements: Mapped[List["StoryRequirement"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        order_by="StoryRequirement.id",
    )


class StoryRequirement(Base):
    """A functional or non-functional requirement from one analysis version."""

    __tablename__ = "story_requirements"
    __table_args__ = (
        UniqueConstraint(
            "analysis_id", "requirement_id", name="uq_story_requirements_analysis_req"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    analysis_id: Mapped[int] = mapped_column(
        ForeignKey("story_analyses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requirement_id: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # functional | non_functional
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    testability_status: Mapped[str] = mapped_column(String(32), nullable=False)
    source_acceptance_criterion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    analysis: Mapped[StoryAnalysis] = relationship(back_populates="requirements")


class StoryRefinement(Base, TimestampMixin):
    """One refinement run: reviewer findings, the resolver's proposal, and the outcome."""

    __tablename__ = "story_refinements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    refinement_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    story_record_id: Mapped[int] = mapped_column(
        ForeignKey("stories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    base_analysis_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="proposed")
    provider: Mapped[str] = mapped_column(String(100), nullable=False)
    provider_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    original: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    reviewers: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    findings: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    proposal: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    applied_analysis_version: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
