"""Business logic for mapping approved test cases to existing automation."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.models.automation_mapping import AutomationMapping
from app.models.test_case_management import TestCaseRecord, TestCaseVersion
from app.schemas.automation_mapping import (
    ApprovedCaseMappingSummary,
    AutomationClassification,
    AutomationFramework,
    AutomationMappingResponse,
    AutomationType,
    CreateAutomationMappingRequest,
    DiscoverMappingsRequest,
    DiscoverMappingsResponse,
    DiscoveredScriptResponse,
    MappingStatus,
    MappingSuggestionResponse,
    StoryAutomationMappingResponse,
    UpdateAutomationMappingRequest,
)
from app.schemas.test_case_management import ReviewStatus
from app.services.automation_discovery import (
    PERMITTED_TEST_ROOTS,
    DiscoveredScript,
    discover_scripts,
    explicit_matches_for_case,
    normalize_script_path,
    resolve_project_root,
)

logger = get_logger(__name__)

_ACTIVE_STATUSES = {
    MappingStatus.MAPPED.value,
    MappingStatus.NEEDS_REVIEW.value,
}


class AutomationMappingService:
    """Discover scripts and manage QA-confirmed automation mappings."""

    def __init__(self, project_root: Optional[Path] = None) -> None:
        self._project_root = resolve_project_root(project_root)

    def health_note(self) -> str:
        return (
            "Automation mapping can discover Playwright and pytest scripts under "
            "e2e/ and backend/tests/, and link them to QA-approved test case versions. "
            "Discovery never creates approved mappings and does not execute tests."
        )

    def discover(
        self, db: Session, request: DiscoverMappingsRequest
    ) -> DiscoverMappingsResponse:
        story_id = request.story_id
        approved = self._approved_records(db, story_id)
        scripts = discover_scripts(self._project_root)
        existing = self._list_mappings_for_story(db, story_id)
        existing_by_case = self._group_by_case(existing)

        suggestions: List[MappingSuggestionResponse] = []
        for record, version in approved:
            matches = explicit_matches_for_case(scripts, record.test_case_id)
            for script in matches:
                if self._already_mapped_to_script(
                    existing_by_case.get(record.test_case_id, []),
                    version.id,
                    script,
                ):
                    continue
                suggestions.append(
                    MappingSuggestionResponse(
                        test_case_id=record.test_case_id,
                        approved_version_id=version.id,
                        approved_version_number=version.version_number,
                        title=version.title,
                        framework=script.framework,
                        script_path=script.script_path,
                        test_identifier=script.test_identifier,
                        automation_type=script.automation_type,
                        match_reason=(
                            f"Explicit reference to {record.test_case_id} in script "
                            "content or tags"
                        ),
                        suggested_status=MappingStatus.NEEDS_REVIEW,
                        automation_classification=AutomationClassification.MANUAL_ONLY,
                    )
                )

        summaries = [
            self._case_summary(record, version, existing_by_case.get(record.test_case_id, []))
            for record, version in approved
        ]
        return DiscoverMappingsResponse(
            story_id=story_id,
            scanned_roots=list(PERMITTED_TEST_ROOTS),
            discovered_scripts=[self._to_discovered(script) for script in scripts],
            suggestions=suggestions,
            test_cases=summaries,
            note=(
                "Suggestions require QA confirmation. Filename similarity alone is "
                "never treated as a match, and no mappings were created."
            ),
        )

    def get_story_mappings(
        self, db: Session, story_id: str
    ) -> StoryAutomationMappingResponse:
        story_id = story_id.strip()
        approved = self._approved_records(db, story_id)
        existing = self._list_mappings_for_story(db, story_id)
        existing_by_case = self._group_by_case(existing)
        summaries = [
            self._case_summary(record, version, existing_by_case.get(record.test_case_id, []))
            for record, version in approved
        ]
        return StoryAutomationMappingResponse(
            story_id=story_id,
            approved_count=len(summaries),
            automated_count=sum(
                1
                for item in summaries
                if item.automation_classification == AutomationClassification.AUTOMATED
            ),
            manual_only_count=sum(
                1
                for item in summaries
                if item.automation_classification == AutomationClassification.MANUAL_ONLY
            ),
            needs_review_count=sum(
                1 for item in summaries if item.mapping_status == MappingStatus.NEEDS_REVIEW
            ),
            disabled_count=sum(
                1 for item in summaries if item.mapping_status == MappingStatus.DISABLED
            ),
            test_cases=summaries,
        )

    def create_mapping(
        self, db: Session, request: CreateAutomationMappingRequest
    ) -> AutomationMappingResponse:
        record, version = self._require_approved_case(
            db, request.story_id, request.test_case_id
        )
        script_path = self._validated_script_path(request.script_path)
        test_identifier = request.test_identifier.strip()
        self._assert_no_active_duplicate(
            db,
            approved_version_id=version.id,
            script_path=script_path,
            test_identifier=test_identifier,
        )

        mapping = AutomationMapping(
            mapping_id=self._allocate_mapping_id(db),
            story_id=record.story_id,
            test_case_id=record.test_case_id,
            test_case_record_id=record.id,
            approved_version_id=version.id,
            framework=request.framework.value,
            script_path=script_path,
            test_identifier=test_identifier,
            mapping_status=request.mapping_status.value,
            automation_type=request.automation_type.value,
        )
        db.add(mapping)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise AppException(
                "An active mapping already exists for this approved version, script, and test",
                status_code=409,
                code="duplicate_mapping",
                details={
                    "test_case_id": record.test_case_id,
                    "approved_version_id": version.id,
                    "script_path": script_path,
                    "test_identifier": test_identifier,
                },
            ) from exc
        db.refresh(mapping)
        logger.info(
            "Created automation mapping mapping_id=%s test_case_id=%s status=%s",
            mapping.mapping_id,
            mapping.test_case_id,
            mapping.mapping_status,
        )
        return self._to_mapping_response(mapping, version)

    def update_mapping(
        self,
        db: Session,
        mapping_id: str,
        request: UpdateAutomationMappingRequest,
    ) -> AutomationMappingResponse:
        mapping = self._require_mapping(db, mapping_id)
        provided = request.model_fields_set
        if "script_path" in provided and request.script_path is not None:
            mapping.script_path = self._validated_script_path(request.script_path)
        if "test_identifier" in provided and request.test_identifier is not None:
            mapping.test_identifier = request.test_identifier
        if "framework" in provided and request.framework is not None:
            mapping.framework = request.framework.value
        if "automation_type" in provided and request.automation_type is not None:
            mapping.automation_type = request.automation_type.value
        if "mapping_status" in provided and request.mapping_status is not None:
            mapping.mapping_status = request.mapping_status.value

        if mapping.mapping_status in _ACTIVE_STATUSES:
            self._assert_no_active_duplicate(
                db,
                approved_version_id=mapping.approved_version_id,
                script_path=mapping.script_path,
                test_identifier=mapping.test_identifier,
                exclude_mapping_id=mapping.mapping_id,
            )

        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise AppException(
                "An active mapping already exists for this approved version, script, and test",
                status_code=409,
                code="duplicate_mapping",
            ) from exc
        db.refresh(mapping)
        version = mapping.approved_version
        return self._to_mapping_response(mapping, version)

    def delete_mapping(self, db: Session, mapping_id: str) -> None:
        mapping = self._require_mapping(db, mapping_id)
        db.delete(mapping)
        db.commit()
        logger.info("Deleted automation mapping mapping_id=%s", mapping_id)

    def classification_for_version(
        self, db: Session, *, story_id: str, test_case_id: str, approved_version_id: int
    ) -> Tuple[AutomationClassification, MappingStatus, Optional[AutomationMapping]]:
        stmt = (
            select(AutomationMapping)
            .where(
                AutomationMapping.story_id == story_id,
                AutomationMapping.test_case_id == test_case_id,
                AutomationMapping.approved_version_id == approved_version_id,
            )
            .order_by(AutomationMapping.updated_at.desc(), AutomationMapping.id.desc())
        )
        mappings = list(db.scalars(stmt).all())
        mapped = next(
            (item for item in mappings if item.mapping_status == MappingStatus.MAPPED.value),
            None,
        )
        if mapped is not None:
            return (
                AutomationClassification.AUTOMATED,
                MappingStatus.MAPPED,
                mapped,
            )
        needs_review = next(
            (
                item
                for item in mappings
                if item.mapping_status == MappingStatus.NEEDS_REVIEW.value
            ),
            None,
        )
        if needs_review is not None:
            return (
                AutomationClassification.MANUAL_ONLY,
                MappingStatus.NEEDS_REVIEW,
                needs_review,
            )
        disabled = next(
            (
                item
                for item in mappings
                if item.mapping_status == MappingStatus.DISABLED.value
            ),
            None,
        )
        if disabled is not None:
            return (
                AutomationClassification.MANUAL_ONLY,
                MappingStatus.DISABLED,
                disabled,
            )
        return AutomationClassification.MANUAL_ONLY, MappingStatus.UNMAPPED, None

    def _validated_script_path(self, script_path: str) -> str:
        try:
            return normalize_script_path(
                script_path, project_root=self._project_root, must_exist=True
            )
        except FileNotFoundError as exc:
            raise AppException(
                "Script file does not exist in the project test directories",
                status_code=422,
                code="script_not_found",
                details={"script_path": script_path},
            ) from exc
        except ValueError as exc:
            raise AppException(
                str(exc),
                status_code=422,
                code="invalid_script_path",
                details={"script_path": script_path},
            ) from exc

    def _assert_no_active_duplicate(
        self,
        db: Session,
        *,
        approved_version_id: int,
        script_path: str,
        test_identifier: str,
        exclude_mapping_id: Optional[str] = None,
    ) -> None:
        stmt = select(AutomationMapping).where(
            AutomationMapping.approved_version_id == approved_version_id,
            AutomationMapping.script_path == script_path,
            AutomationMapping.test_identifier == test_identifier,
            AutomationMapping.mapping_status.in_(sorted(_ACTIVE_STATUSES)),
        )
        if exclude_mapping_id:
            stmt = stmt.where(AutomationMapping.mapping_id != exclude_mapping_id)
        existing = db.scalars(stmt).first()
        if existing is not None:
            raise AppException(
                "An active mapping already exists for this approved version, script, and test",
                status_code=409,
                code="duplicate_mapping",
                details={
                    "mapping_id": existing.mapping_id,
                    "approved_version_id": approved_version_id,
                    "script_path": script_path,
                    "test_identifier": test_identifier,
                },
            )

    def _allocate_mapping_id(self, db: Session) -> str:
        for _ in range(5):
            candidate = f"MAP-{uuid.uuid4().hex[:12].upper()}"
            existing = db.scalar(
                select(AutomationMapping.id).where(
                    AutomationMapping.mapping_id == candidate
                )
            )
            if existing is None:
                return candidate
        raise AppException(
            "Could not allocate a unique mapping id",
            status_code=500,
            code="mapping_id_allocation_failed",
        )

    def _approved_records(
        self, db: Session, story_id: str
    ) -> List[Tuple[TestCaseRecord, TestCaseVersion]]:
        stmt = (
            select(TestCaseRecord)
            .where(
                TestCaseRecord.story_id == story_id,
                TestCaseRecord.review_status == ReviewStatus.APPROVED.value,
            )
            .options(selectinload(TestCaseRecord.versions))
            .order_by(TestCaseRecord.test_case_id)
        )
        records = list(db.scalars(stmt).all())
        selected: List[Tuple[TestCaseRecord, TestCaseVersion]] = []
        for record in records:
            version = self._approved_snapshot(record)
            selected.append((record, version))
        return selected

    def _require_approved_case(
        self, db: Session, story_id: str, test_case_id: str
    ) -> Tuple[TestCaseRecord, TestCaseVersion]:
        stmt = (
            select(TestCaseRecord)
            .where(
                TestCaseRecord.story_id == story_id,
                TestCaseRecord.test_case_id == test_case_id,
            )
            .options(selectinload(TestCaseRecord.versions))
        )
        record = db.scalars(stmt).first()
        if record is None:
            raise AppException(
                "Test case not found for this story",
                status_code=404,
                code="not_found",
                details={"story_id": story_id, "test_case_id": test_case_id},
            )
        if record.review_status != ReviewStatus.APPROVED.value:
            raise AppException(
                "Only approved test case versions can be mapped",
                status_code=422,
                code="test_case_not_approved",
                details={
                    "test_case_id": test_case_id,
                    "review_status": record.review_status,
                },
            )
        return record, self._approved_snapshot(record)

    def _approved_snapshot(self, record: TestCaseRecord) -> TestCaseVersion:
        for version in record.versions:
            if (
                version.version_number == record.current_version
                and version.is_approved_snapshot
            ):
                return version
        raise AppException(
            "Approved test case is missing its approved version snapshot",
            status_code=409,
            code="approved_version_missing",
            details={
                "test_case_id": record.test_case_id,
                "current_version": record.current_version,
            },
        )

    def _list_mappings_for_story(
        self, db: Session, story_id: str
    ) -> List[AutomationMapping]:
        stmt = (
            select(AutomationMapping)
            .where(AutomationMapping.story_id == story_id)
            .options(selectinload(AutomationMapping.approved_version))
            .order_by(
                AutomationMapping.test_case_id,
                AutomationMapping.updated_at.desc(),
                AutomationMapping.id.desc(),
            )
        )
        return list(db.scalars(stmt).all())

    def _require_mapping(self, db: Session, mapping_id: str) -> AutomationMapping:
        cleaned = mapping_id.strip()
        stmt = (
            select(AutomationMapping)
            .where(AutomationMapping.mapping_id == cleaned)
            .options(selectinload(AutomationMapping.approved_version))
        )
        mapping = db.scalars(stmt).first()
        if mapping is None:
            raise AppException(
                "Automation mapping not found",
                status_code=404,
                code="not_found",
                details={"mapping_id": cleaned},
            )
        return mapping

    def _group_by_case(
        self, mappings: Sequence[AutomationMapping]
    ) -> Dict[str, List[AutomationMapping]]:
        grouped: Dict[str, List[AutomationMapping]] = {}
        for mapping in mappings:
            grouped.setdefault(mapping.test_case_id, []).append(mapping)
        return grouped

    def _already_mapped_to_script(
        self,
        mappings: Sequence[AutomationMapping],
        approved_version_id: int,
        script: DiscoveredScript,
    ) -> bool:
        for mapping in mappings:
            if (
                mapping.approved_version_id == approved_version_id
                and mapping.script_path == script.script_path
                and mapping.test_identifier == script.test_identifier
                and mapping.mapping_status in _ACTIVE_STATUSES
            ):
                return True
        return False

    def _case_summary(
        self,
        record: TestCaseRecord,
        version: TestCaseVersion,
        mappings: Sequence[AutomationMapping],
    ) -> ApprovedCaseMappingSummary:
        version_mappings = [
            item for item in mappings if item.approved_version_id == version.id
        ]
        responses = [
            self._to_mapping_response(item, item.approved_version or version)
            for item in version_mappings
        ]
        if any(item.mapping_status == MappingStatus.MAPPED for item in responses):
            classification = AutomationClassification.AUTOMATED
            status = MappingStatus.MAPPED
        elif any(item.mapping_status == MappingStatus.NEEDS_REVIEW for item in responses):
            classification = AutomationClassification.MANUAL_ONLY
            status = MappingStatus.NEEDS_REVIEW
        elif any(item.mapping_status == MappingStatus.DISABLED for item in responses):
            classification = AutomationClassification.MANUAL_ONLY
            status = MappingStatus.DISABLED
        else:
            classification = AutomationClassification.MANUAL_ONLY
            status = MappingStatus.UNMAPPED
        return ApprovedCaseMappingSummary(
            test_case_id=record.test_case_id,
            title=version.title,
            approved_version_id=version.id,
            approved_version_number=version.version_number,
            automation_classification=classification,
            mapping_status=status,
            mappings=responses,
        )

    def _to_discovered(self, script: DiscoveredScript) -> DiscoveredScriptResponse:
        return DiscoveredScriptResponse(
            framework=script.framework,
            script_path=script.script_path,
            test_identifier=script.test_identifier,
            automation_type=script.automation_type,
            tags=list(script.tags),
            referenced_test_case_ids=list(script.referenced_test_case_ids),
        )

    def _to_mapping_response(
        self, mapping: AutomationMapping, version: TestCaseVersion
    ) -> AutomationMappingResponse:
        status = MappingStatus(mapping.mapping_status)
        classification = (
            AutomationClassification.AUTOMATED
            if status == MappingStatus.MAPPED
            else AutomationClassification.MANUAL_ONLY
        )
        return AutomationMappingResponse(
            mapping_id=mapping.mapping_id,
            story_id=mapping.story_id,
            test_case_id=mapping.test_case_id,
            approved_version_id=mapping.approved_version_id,
            approved_version_number=version.version_number,
            framework=AutomationFramework(mapping.framework),
            script_path=mapping.script_path,
            test_identifier=mapping.test_identifier,
            mapping_status=status,
            automation_type=AutomationType(mapping.automation_type),
            automation_classification=classification,
            created_at=mapping.created_at,
            updated_at=mapping.updated_at,
        )
