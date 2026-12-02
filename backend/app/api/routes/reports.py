"""QA reports: dashboard summary, story traceability, and run results."""

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.reports import ReportSummary, RunReport, StoryReport
from app.services.report_markdown import run_markdown, story_markdown
from app.services.report_service import ReportService

router = APIRouter(tags=["reports"])


def _markdown(text: str, filename: str) -> PlainTextResponse:
    return PlainTextResponse(
        text,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _safe(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in name)


@router.get("/summary", response_model=ReportSummary, summary="Coverage and results across stories")
def summary(db: Session = Depends(get_db)) -> ReportSummary:
    return ReportService().summary(db)


@router.get(
    "/stories/{story_id}",
    response_model=StoryReport,
    summary="Traceability report for one story",
    description="Requirements -> test cases -> review status, automation, and latest result, plus coverage and gaps.",
)
def story_report(story_id: str, db: Session = Depends(get_db)) -> StoryReport:
    return ReportService().story_report(db, story_id)


@router.get("/stories/{story_id}/markdown", summary="Story report as Markdown")
def story_report_markdown(story_id: str, db: Session = Depends(get_db)) -> PlainTextResponse:
    report = ReportService().story_report(db, story_id)
    return _markdown(story_markdown(report), f"qa-report-{_safe(story_id)}.md")


@router.get("/runs/{run_id}", response_model=RunReport, summary="Results report for one run")
def run_report(run_id: str, db: Session = Depends(get_db)) -> RunReport:
    return ReportService().run_report(db, run_id)


@router.get("/runs/{run_id}/markdown", summary="Run report as Markdown")
def run_report_markdown(run_id: str, db: Session = Depends(get_db)) -> PlainTextResponse:
    report = ReportService().run_report(db, run_id)
    return _markdown(run_markdown(report), f"run-report-{_safe(run_id)}.md")
