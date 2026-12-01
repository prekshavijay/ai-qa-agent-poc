"""QA execution run endpoints.

Supports creating runs, recording manual results, executing confirmed mapped
Playwright/pytest scripts, and serving execution artifacts safely.
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.qa_execution import (
    CreateExecutionRunRequest,
    ExecuteRunResponse,
    ExecutionArtifactListResponse,
    ExecutionRunDetailResponse,
    ExecutionRunListResponse,
    QaExecutionHealthResponse,
    RecordExecutionResultRequest,
)
from app.services.qa_execution_service import QaExecutionService

router = APIRouter(tags=["qa-execution"])


def _service() -> QaExecutionService:
    return QaExecutionService()


@router.get(
    "/health",
    response_model=QaExecutionHealthResponse,
    summary="QA execution health",
)
async def qa_execution_health() -> QaExecutionHealthResponse:
    return QaExecutionHealthResponse(
        status="ok",
        module="qa_execution",
        note=(
            "Execution runs can be created from QA-approved test cases. "
            "Confirmed mapped Playwright and pytest scripts can be executed "
            "locally. Manual-only cases stay not_run until recorded by hand."
        ),
    )


@router.post(
    "/runs",
    response_model=ExecutionRunDetailResponse,
    summary="Create an execution run",
    description=(
        "Creates a run for the selected approved test cases. Each case is "
        "stored as not_run and linked to the approved version."
    ),
)
async def create_execution_run(
    request: CreateExecutionRunRequest,
    db: Session = Depends(get_db),
) -> ExecutionRunDetailResponse:
    return _service().create_run(db, request)


@router.get(
    "/runs",
    response_model=ExecutionRunListResponse,
    summary="List execution runs",
)
async def list_execution_runs(
    story_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> ExecutionRunListResponse:
    return _service().list_runs(db, story_id=story_id)


@router.get(
    "/runs/{run_id}",
    response_model=ExecutionRunDetailResponse,
    summary="Get an execution run and its results",
)
async def get_execution_run(
    run_id: str,
    db: Session = Depends(get_db),
) -> ExecutionRunDetailResponse:
    return _service().get_run(db, run_id)


@router.post(
    "/runs/{run_id}/results",
    response_model=ExecutionRunDetailResponse,
    summary="Record or update one execution result",
    description=(
        "Updates the existing result row for a test case in this run and "
        "recalculates run counts. Does not execute the test case."
    ),
)
async def record_execution_result(
    run_id: str,
    payload: RecordExecutionResultRequest,
    db: Session = Depends(get_db),
) -> ExecutionRunDetailResponse:
    return _service().record_result(db, run_id, payload)


@router.post(
    "/runs/{run_id}/execute",
    response_model=ExecuteRunResponse,
    summary="Execute confirmed automated mappings for a run",
    description=(
        "Executes only QA-confirmed mappings with status mapped. Script paths "
        "come from stored mappings and are re-validated. Manual-only, "
        "needs_review, and disabled cases are left not_run."
    ),
)
def execute_run(
    run_id: str,
    db: Session = Depends(get_db),
) -> ExecuteRunResponse:
    # Plain `def` (not `async def`): the service blocks on subprocess.run for
    # up to the per-script timeout, so FastAPI must run it in its threadpool
    # instead of on the event loop.
    return _service().execute_run(db, run_id)


@router.get(
    "/runs/{run_id}/results/{test_case_id}/artifacts",
    response_model=ExecutionArtifactListResponse,
    summary="List safe evidence artifact names for a result",
)
async def list_result_artifacts(
    run_id: str,
    test_case_id: str,
    db: Session = Depends(get_db),
) -> ExecutionArtifactListResponse:
    artifacts = _service().list_artifacts(db, run_id, test_case_id)
    return ExecutionArtifactListResponse(
        run_id=run_id.strip(),
        test_case_id=test_case_id.strip(),
        artifacts=artifacts,
    )


@router.get(
    "/runs/{run_id}/results/{test_case_id}/artifacts/{artifact_name}",
    summary="Download one evidence artifact",
    response_class=FileResponse,
)
async def download_result_artifact(
    run_id: str,
    test_case_id: str,
    artifact_name: str,
    db: Session = Depends(get_db),
) -> FileResponse:
    path = _service().open_artifact(db, run_id, test_case_id, artifact_name)
    return FileResponse(
        path=path,
        filename=path.name,
        media_type="text/plain" if path.suffix in {".log", ".txt"} else None,
    )
