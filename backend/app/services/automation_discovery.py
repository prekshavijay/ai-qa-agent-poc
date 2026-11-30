"""Deterministic discovery of existing Playwright and pytest automation files.

Only frameworks present in this repository are supported. Discovery never
executes scripts and never creates approved mappings.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Set

from app.schemas.automation_mapping import AutomationFramework, AutomationType

# Repo-relative roots that contain product automation in this POC.
PERMITTED_TEST_ROOTS: tuple[str, ...] = ("e2e", "backend/tests")

_TC_ID_RE = re.compile(r"\bTC-\d{3,}\b")
_PLAYWRIGHT_TEST_RE = re.compile(
    r"""(?m)^\s*(?:test(?:\.only|\.skip|\.fix)?)\s*\(\s*(['"])(?P<title>(?:\\.|(?!\1).)*)\1"""
)
_PYTEST_DEF_RE = re.compile(r"(?m)^(?:async\s+)?def\s+(?P<name>test_[A-Za-z0-9_]+)\s*\(")
_TAG_RE = re.compile(
    r"""(?:@pytest\.mark\.(?P<mark>[A-Za-z0-9_]+)|tag\s*:\s*['"](?P<tag>[^'"]+)['"]|test_case_id\s*[:=]\s*['"]?(?P<tc>TC-\d+)['"]?)""",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DiscoveredScript:
    framework: AutomationFramework
    script_path: str
    test_identifier: str
    automation_type: AutomationType
    tags: List[str] = field(default_factory=list)
    referenced_test_case_ids: List[str] = field(default_factory=list)


def resolve_project_root(project_root: Optional[Path] = None) -> Path:
    if project_root is not None:
        return project_root.resolve()
    # backend/app/services/automation_discovery.py → repo root
    return Path(__file__).resolve().parents[3]


def permitted_roots(project_root: Path) -> List[Path]:
    roots: List[Path] = []
    for relative in PERMITTED_TEST_ROOTS:
        candidate = (project_root / relative).resolve()
        if candidate.is_dir():
            roots.append(candidate)
    return roots


def normalize_script_path(
    script_path: str,
    *,
    project_root: Optional[Path] = None,
    must_exist: bool = True,
) -> str:
    """Return a repo-relative POSIX path inside a permitted test root."""
    root = resolve_project_root(project_root)
    raw = script_path.strip().replace("\\", "/")
    if not raw:
        raise ValueError("script_path must not be empty")
    if raw.startswith("~"):
        raise ValueError("Home-directory paths are not allowed")

    candidate = Path(raw)
    if candidate.is_absolute():
        resolved = candidate.resolve()
    else:
        # Reject obvious traversal before join.
        parts = Path(raw).parts
        if any(part == ".." for part in parts):
            raise ValueError("Script path must stay inside the project test directories")
        resolved = (root / raw).resolve()

    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("Script path must stay inside the project test directories") from exc

    relative_posix = relative.as_posix()
    if not any(
        relative_posix == allowed or relative_posix.startswith(f"{allowed}/")
        for allowed in PERMITTED_TEST_ROOTS
    ):
        raise ValueError(
            "Script path must be under e2e/ or backend/tests/"
        )

    if must_exist and not resolved.is_file():
        raise FileNotFoundError(f"Script file does not exist: {relative_posix}")
    return relative_posix


def discover_scripts(project_root: Optional[Path] = None) -> List[DiscoveredScript]:
    root = resolve_project_root(project_root)
    discovered: List[DiscoveredScript] = []
    for relative in PERMITTED_TEST_ROOTS:
        directory = (root / relative).resolve()
        if not directory.is_dir():
            continue
        if relative == "e2e":
            discovered.extend(_discover_playwright(root, directory))
        elif relative == "backend/tests":
            discovered.extend(_discover_pytest(root, directory))
    discovered.sort(key=lambda item: (item.script_path, item.test_identifier))
    return discovered


def _discover_playwright(project_root: Path, directory: Path) -> List[DiscoveredScript]:
    results: List[DiscoveredScript] = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix not in {".ts", ".js", ".mjs"}:
            continue
        if not (
            path.name.endswith(".spec.ts")
            or path.name.endswith(".spec.js")
            or path.name.endswith(".test.ts")
            or path.name.endswith(".test.js")
        ):
            continue
        if path.name in {"helpers.ts", "helpers.js"}:
            continue
        relative = path.relative_to(project_root).as_posix()
        text = path.read_text(encoding="utf-8")
        titles = [match.group("title") for match in _PLAYWRIGHT_TEST_RE.finditer(text)]
        if not titles:
            # File exists but has no extractable tests; still surface the file.
            results.append(
                DiscoveredScript(
                    framework=AutomationFramework.PLAYWRIGHT,
                    script_path=relative,
                    test_identifier=path.stem,
                    automation_type=AutomationType.UI,
                    tags=_extract_tags(text),
                    referenced_test_case_ids=_unique_ids(_TC_ID_RE.findall(text)),
                )
            )
            continue
        for title in titles:
            # Limit the search window to the test declaration area when possible.
            chunk = _chunk_around(text, title)
            results.append(
                DiscoveredScript(
                    framework=AutomationFramework.PLAYWRIGHT,
                    script_path=relative,
                    test_identifier=title,
                    automation_type=AutomationType.UI,
                    tags=_extract_tags(chunk),
                    referenced_test_case_ids=_unique_ids(_TC_ID_RE.findall(chunk)),
                )
            )
    return results


def _discover_pytest(project_root: Path, directory: Path) -> List[DiscoveredScript]:
    results: List[DiscoveredScript] = []
    for path in sorted(directory.rglob("test_*.py")):
        if not path.is_file():
            continue
        if path.name == "__init__.py":
            continue
        relative = path.relative_to(project_root).as_posix()
        text = path.read_text(encoding="utf-8")
        names = [match.group("name") for match in _PYTEST_DEF_RE.finditer(text)]
        if not names:
            results.append(
                DiscoveredScript(
                    framework=AutomationFramework.PYTEST,
                    script_path=relative,
                    test_identifier=path.stem,
                    automation_type=AutomationType.API,
                    tags=_extract_tags(text),
                    referenced_test_case_ids=_unique_ids(_TC_ID_RE.findall(text)),
                )
            )
            continue
        for name in names:
            chunk = _chunk_around(text, name)
            results.append(
                DiscoveredScript(
                    framework=AutomationFramework.PYTEST,
                    script_path=relative,
                    test_identifier=name,
                    automation_type=AutomationType.API,
                    tags=_extract_tags(chunk),
                    referenced_test_case_ids=_unique_ids(_TC_ID_RE.findall(chunk)),
                )
            )
    return results


def _extract_tags(text: str) -> List[str]:
    tags: List[str] = []
    for match in _TAG_RE.finditer(text):
        value = match.group("mark") or match.group("tag") or match.group("tc")
        if value and value not in tags:
            tags.append(value)
    return tags


def _unique_ids(values: Iterable[str]) -> List[str]:
    seen: Set[str] = set()
    ordered: List[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            ordered.append(value)
    return ordered


def _chunk_around(text: str, needle: str, radius: int = 500) -> str:
    index = text.find(needle)
    if index < 0:
        return text
    start = max(0, index - radius)
    end = min(len(text), index + len(needle) + radius)
    return text[start:end]


def explicit_matches_for_case(
    scripts: Sequence[DiscoveredScript], test_case_id: str
) -> List[DiscoveredScript]:
    """Return scripts that explicitly reference the test case ID or tag.

    Filename similarity alone is intentionally ignored.
    """
    matches: List[DiscoveredScript] = []
    for script in scripts:
        if test_case_id in script.referenced_test_case_ids:
            matches.append(script)
            continue
        if test_case_id in script.tags:
            matches.append(script)
            continue
        if test_case_id in script.test_identifier:
            matches.append(script)
    return matches
