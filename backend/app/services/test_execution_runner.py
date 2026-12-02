"""Safe local subprocess runner for mapped Playwright and pytest tests.

Commands are always argument lists. Script paths are re-validated against the
permitted test directories. User-supplied shell strings are never used.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from app.schemas.automation_mapping import AutomationFramework
from app.services.automation_discovery import normalize_script_path, resolve_project_root

DEFAULT_TIMEOUT_SECONDS = 180

_SECRET_PATTERNS = [
    (
        re.compile(
            r"(?i)(api[_-]?key|token|secret|password|authorization)\s*[:=]\s*.+"
        ),
        r"\1=[REDACTED]",
    ),
    (
        re.compile(r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*"),
        "Bearer [REDACTED]",
    ),
]

_SAFE_PYTEST_ID = re.compile(r"^test_[A-Za-z0-9_]+$")
_SAFE_ARTIFACT_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


@dataclass
class SubprocessResult:
    command: List[str]
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    started_at: datetime
    completed_at: datetime
    duration_seconds: float


@dataclass
class CaseExecutionOutcome:
    status: str  # passed | failed | blocked
    actual_result: str
    error_details: Optional[str]
    evidence: Dict[str, object] = field(default_factory=dict)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    duration_seconds: float = 0.0


SubprocessRunner = Callable[
    [Sequence[str], Path, Dict[str, str], float],
    SubprocessResult,
]


def redact_secrets(text: str) -> str:
    cleaned = text
    for pattern, replacement in _SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def default_subprocess_runner(
    command: Sequence[str],
    cwd: Path,
    env: Dict[str, str],
    timeout_seconds: float,
) -> SubprocessResult:
    started = datetime.now(timezone.utc)
    try:
        completed = subprocess.run(
            list(command),
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
            shell=False,
        )
        ended = datetime.now(timezone.utc)
        return SubprocessResult(
            command=list(command),
            exit_code=int(completed.returncode),
            stdout=redact_secrets(completed.stdout or ""),
            stderr=redact_secrets(completed.stderr or ""),
            timed_out=False,
            started_at=started,
            completed_at=ended,
            duration_seconds=(ended - started).total_seconds(),
        )
    except subprocess.TimeoutExpired as exc:
        ended = datetime.now(timezone.utc)
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return SubprocessResult(
            command=list(command),
            exit_code=-1,
            stdout=redact_secrets(stdout),
            stderr=redact_secrets(stderr or "Execution timed out"),
            timed_out=True,
            started_at=started,
            completed_at=ended,
            duration_seconds=(ended - started).total_seconds(),
        )


def artifacts_root(project_root: Optional[Path] = None) -> Path:
    root = resolve_project_root(project_root)
    return (root / "artifacts" / "qa-execution").resolve()


def case_artifact_dir(
    run_id: str,
    test_case_id: str,
    *,
    project_root: Optional[Path] = None,
) -> Path:
    root = artifacts_root(project_root)
    safe_run = _safe_segment(run_id)
    safe_case = _safe_segment(test_case_id)
    path = (root / safe_run / safe_case).resolve()
    path.relative_to(root)
    return path


def resolve_evidence_file(
    run_id: str,
    test_case_id: str,
    artifact_name: str,
    *,
    project_root: Optional[Path] = None,
) -> Path:
    if not _SAFE_ARTIFACT_NAME.match(artifact_name):
        raise ValueError("Invalid artifact name")
    directory = case_artifact_dir(run_id, test_case_id, project_root=project_root)
    candidate = (directory / artifact_name).resolve()
    candidate.relative_to(directory)
    if not candidate.is_file():
        raise FileNotFoundError(artifact_name)
    return candidate


def list_artifact_names(
    run_id: str,
    test_case_id: str,
    *,
    project_root: Optional[Path] = None,
) -> List[str]:
    """Return safe basename-only artifact files for a case, if the folder exists."""
    directory = case_artifact_dir(run_id, test_case_id, project_root=project_root)
    if not directory.is_dir():
        return []
    names: List[str] = []
    for path in sorted(directory.iterdir()):
        if path.is_file() and _SAFE_ARTIFACT_NAME.match(path.name):
            names.append(path.name)
    return names


def build_playwright_command(
    *,
    script_path: str,
    test_identifier: str,
    project_root: Path,
) -> List[str]:
    relative = normalize_script_path(
        script_path, project_root=project_root, must_exist=True
    )
    if not relative.startswith("e2e/"):
        raise ValueError("Playwright scripts must live under e2e/")
    if not test_identifier.strip():
        raise ValueError("Playwright test identifier is required")
    # Escape for -g so we select only the mapped title, not unrelated tests.
    grep_pattern = f"^{re.escape(test_identifier.strip())}$"
    npx = shutil.which("npx")
    if not npx:
        raise FileNotFoundError("npx is not available on PATH")
    return [
        npx,
        "playwright",
        "test",
        relative,
        "-g",
        grep_pattern,
        "--config=playwright.qa-execution.config.ts",
        "--reporter=line",
    ]


def build_pytest_command(
    *,
    script_path: str,
    test_identifier: str,
    project_root: Path,
) -> List[str]:
    relative = normalize_script_path(
        script_path, project_root=project_root, must_exist=True
    )
    if not relative.startswith("backend/tests/"):
        raise ValueError("pytest scripts must live under backend/tests/")
    identifier = test_identifier.strip()
    if not _SAFE_PYTEST_ID.match(identifier):
        raise ValueError(
            "pytest test identifier must be a simple function name like test_example"
        )
    # Node ID relative to the backend working directory.
    backend_relative = relative[len("backend/") :]
    node_id = f"{backend_relative}::{identifier}"
    return [sys.executable, "-m", "pytest", node_id, "-q", "--tb=short"]


def execute_mapped_test(
    *,
    framework: AutomationFramework,
    script_path: str,
    test_identifier: str,
    run_id: str,
    test_case_id: str,
    mapping_id: str,
    project_root: Optional[Path] = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    runner: Optional[SubprocessRunner] = None,
) -> CaseExecutionOutcome:
    root = resolve_project_root(project_root)
    run = runner or default_subprocess_runner
    artifact_dir = case_artifact_dir(run_id, test_case_id, project_root=root)
    artifact_dir.mkdir(parents=True, exist_ok=True)

    try:
        relative = normalize_script_path(
            script_path, project_root=root, must_exist=True
        )
    except FileNotFoundError:
        return _blocked(
            "Mapped script file is missing",
            evidence=_base_evidence(
                framework=framework,
                script_path=script_path,
                test_identifier=test_identifier,
                mapping_id=mapping_id,
                artifact_dir=artifact_dir,
                project_root=root,
            ),
        )
    except ValueError as exc:
        return _blocked(
            str(exc),
            evidence=_base_evidence(
                framework=framework,
                script_path=script_path,
                test_identifier=test_identifier,
                mapping_id=mapping_id,
                artifact_dir=artifact_dir,
                project_root=root,
            ),
        )

    try:
        if framework == AutomationFramework.PLAYWRIGHT:
            command = build_playwright_command(
                script_path=relative,
                test_identifier=test_identifier,
                project_root=root,
            )
            cwd = root
            env = {
                **os.environ,
                "QA_EXECUTION_OUTPUT_DIR": str(artifact_dir),
                # playwright.servers.ts starts an isolated backend with this
                # interpreter, so specs never touch the live database.
                "QA_BACKEND_PYTHON": sys.executable,
            }
        elif framework == AutomationFramework.PYTEST:
            command = build_pytest_command(
                script_path=relative,
                test_identifier=test_identifier,
                project_root=root,
            )
            cwd = root / "backend"
            env = {**os.environ}
        else:
            return _blocked(
                f"Unsupported framework: {framework.value}",
                evidence=_base_evidence(
                    framework=framework,
                    script_path=relative,
                    test_identifier=test_identifier,
                    mapping_id=mapping_id,
                    artifact_dir=artifact_dir,
                    project_root=root,
                ),
            )
    except (ValueError, FileNotFoundError) as exc:
        return _blocked(
            str(exc),
            evidence=_base_evidence(
                framework=framework,
                script_path=relative,
                test_identifier=test_identifier,
                mapping_id=mapping_id,
                artifact_dir=artifact_dir,
                project_root=root,
            ),
        )

    result = run(command, cwd, env, timeout_seconds)
    _write_text(artifact_dir / "stdout.log", result.stdout)
    _write_text(artifact_dir / "stderr.log", result.stderr)
    _write_text(
        artifact_dir / "command.txt",
        " ".join(_shell_quote_for_log(part) for part in result.command),
    )
    _write_text(artifact_dir / "exit_code.txt", str(result.exit_code))

    artifact_names = sorted(
        path.name
        for path in artifact_dir.iterdir()
        if path.is_file() and _SAFE_ARTIFACT_NAME.match(path.name)
    )
    evidence = _base_evidence(
        framework=framework,
        script_path=relative,
        test_identifier=test_identifier,
        mapping_id=mapping_id,
        artifact_dir=artifact_dir,
        project_root=root,
    )
    evidence.update(
        {
            "exit_code": result.exit_code,
            "timed_out": result.timed_out,
            "command": result.command,
            "artifacts": artifact_names,
        }
    )

    if result.timed_out:
        return CaseExecutionOutcome(
            status="blocked",
            actual_result="Automated execution timed out",
            error_details=(
                f"Timed out after {timeout_seconds:.0f} seconds while running "
                f"{framework.value} test '{test_identifier}'"
            ),
            evidence=evidence,
            started_at=result.started_at,
            completed_at=result.completed_at,
            duration_seconds=result.duration_seconds,
        )

    if result.exit_code == 0:
        return CaseExecutionOutcome(
            status="passed",
            actual_result=(
                f"{framework.value} test '{test_identifier}' passed "
                f"(exit code 0)"
            ),
            error_details=None,
            evidence=evidence,
            started_at=result.started_at,
            completed_at=result.completed_at,
            duration_seconds=result.duration_seconds,
        )

    # Playwright/pytest often use exit code 1 for assertion failures.
    return CaseExecutionOutcome(
        status="failed",
        actual_result=(
            f"{framework.value} test '{test_identifier}' failed "
            f"(exit code {result.exit_code})"
        ),
        error_details=_trim(result.stderr or result.stdout or "Test failed"),
        evidence=evidence,
        started_at=result.started_at,
        completed_at=result.completed_at,
        duration_seconds=result.duration_seconds,
    )


def _base_evidence(
    *,
    framework: AutomationFramework,
    script_path: str,
    test_identifier: str,
    mapping_id: str,
    artifact_dir: Path,
    project_root: Path,
) -> Dict[str, object]:
    try:
        relative_dir = artifact_dir.resolve().relative_to(project_root.resolve()).as_posix()
    except ValueError:
        relative_dir = artifact_dir.as_posix()
    return {
        "source": "automated_execution",
        "framework": framework.value,
        "script_path": script_path,
        "test_identifier": test_identifier,
        "mapping_id": mapping_id,
        "artifact_dir": relative_dir,
        "artifacts": [],
    }


def _blocked(reason: str, *, evidence: Dict[str, object]) -> CaseExecutionOutcome:
    now = datetime.now(timezone.utc)
    return CaseExecutionOutcome(
        status="blocked",
        actual_result="Automated execution was blocked",
        error_details=reason,
        evidence=evidence,
        started_at=now,
        completed_at=now,
        duration_seconds=0.0,
    )


def _write_text(path: Path, content: str) -> None:
    path.write_text(content or "", encoding="utf-8")


def _trim(value: str, limit: int = 4000) -> str:
    cleaned = value.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


def _safe_segment(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    if not cleaned:
        raise ValueError("Invalid path segment")
    return cleaned


def _shell_quote_for_log(value: str) -> str:
    # For log readability only; never passed to a shell.
    if re.fullmatch(r"[A-Za-z0-9_./:=+-]+", value):
        return value
    return repr(value)
