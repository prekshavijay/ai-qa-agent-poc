"""ORM models for immutable Final QA Assessment report snapshots."""

from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.base import TimestampMixin


class QaAssessmentReport(Base, TimestampMixin):
    """Immutable assessment snapshot for one story at one point in time.

    New assessments always insert a new row. Existing reports are never updated
    in place (aside from ORM timestamp bookkeeping on create).
    """

    __tablename__ = "qa_assessment_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    story_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    final_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    rule_version: Mapped[str] = mapped_column(String(64), nullable=False)
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    story_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    analysis_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    summary_counts: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    input_execution_run_ids: Mapped[List[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    decision_reasons: Mapped[List[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    narrative_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")

    criterion_assessments: Mapped[List["QaAcceptanceCriterionAssessment"]] = (
        relationship(
            "QaAcceptanceCriterionAssessment",
            back_populates="report",
            cascade="all, delete-orphan",
            order_by="QaAcceptanceCriterionAssessment.criterion_id",
        )
    )
    evidence_references: Mapped[List["QaAssessmentEvidenceReference"]] = relationship(
        "QaAssessmentEvidenceReference",
        back_populates="report",
        cascade="all, delete-orphan",
        order_by="QaAssessmentEvidenceReference.test_case_id",
    )


class QaAcceptanceCriterionAssessment(Base):
    """Per-acceptance-criterion coverage snapshot within an assessment."""

    __tablename__ = "qa_acceptance_criterion_assessments"
    __table_args__ = (
        UniqueConstraint(
            "assessment_report_id",
            "criterion_id",
            name="uq_qa_ac_assessment_report_criterion",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_report_id: Mapped[int] = mapped_column(
        ForeignKey("qa_assessment_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    criterion_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    original_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    linked_test_case_ids: Mapped[List[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    approved_linked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    manual_statuses: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    automated_statuses: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    coverage_status: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)

    report: Mapped["QaAssessmentReport"] = relationship(
        "QaAssessmentReport", back_populates="criterion_assessments"
    )


class QaAssessmentEvidenceReference(Base):
    """Traceable link from an assessment to recorded execution evidence."""

    __tablename__ = "qa_assessment_evidence_references"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_report_id: Mapped[int] = mapped_column(
        ForeignKey("qa_assessment_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    test_case_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    approved_version_id: Mapped[int] = mapped_column(Integer, nullable=False)
    approved_version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    run_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    result_status: Mapped[str] = mapped_column(String(32), nullable=False)
    mapping_status: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    artifact_names: Mapped[List[str]] = mapped_column(
        JSON, nullable=False, default=list
    )

    report: Mapped["QaAssessmentReport"] = relationship(
        "QaAssessmentReport", back_populates="evidence_references"
    )
