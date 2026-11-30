"""ORM model linking approved test case versions to existing automation scripts."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.base import TimestampMixin
from app.models.test_case_management import TestCaseVersion


class AutomationMapping(Base, TimestampMixin):
    """QA-confirmed link from an approved test case version to a script.

    Only status `mapped` is ready for future automated execution. Statuses
    `needs_review` and `disabled` are stored for review and are not treated as
    executable automation. Duplicate *active* mappings are blocked in the service.
    """

    __tablename__ = "automation_mappings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mapping_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    story_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    test_case_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    test_case_record_id: Mapped[int] = mapped_column(
        ForeignKey("test_case_records.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    approved_version_id: Mapped[int] = mapped_column(
        ForeignKey("test_case_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    framework: Mapped[str] = mapped_column(String(32), nullable=False)
    script_path: Mapped[str] = mapped_column(String(500), nullable=False)
    test_identifier: Mapped[str] = mapped_column(String(500), nullable=False)
    mapping_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="needs_review", index=True
    )
    automation_type: Mapped[str] = mapped_column(String(32), nullable=False)

    approved_version: Mapped[TestCaseVersion] = relationship(
        "TestCaseVersion",
        foreign_keys=[approved_version_id],
    )
