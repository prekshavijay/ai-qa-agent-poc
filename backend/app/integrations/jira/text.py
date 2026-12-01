"""Turn Jira issue fields into plain story text.

Jira Cloud (API v3) returns rich text as Atlassian Document Format (ADF)
JSON. Jira Data Center (API v2) returns wiki-markup strings. Both are
flattened into blocks, then acceptance criteria are taken either from a
dedicated field or from the list under an "Acceptance Criteria" heading.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, List, Tuple

_AC_HEADING = re.compile(r"^\s*(?:h\d\.\s*)?\**\s*acceptance\s+criteria\s*\**\s*:?\s*\**\s*$", re.IGNORECASE)
_WIKI_HEADING = re.compile(r"^\s*h\d\.\s+")
_WIKI_ITEM = re.compile(r"^\s*(?:[*#-]+|\d+[.)])\s+")


@dataclass
class Block:
    kind: str  # heading | paragraph | item
    text: str


def _inline_text(node: Any) -> str:
    if isinstance(node, dict):
        if node.get("type") == "text":
            return str(node.get("text", ""))
        if node.get("type") == "hardBreak":
            return "\n"
        if node.get("type") in ("mention", "emoji", "inlineCard"):
            attrs = node.get("attrs") or {}
            return str(attrs.get("text") or attrs.get("shortName") or attrs.get("url") or "")
        return "".join(_inline_text(child) for child in node.get("content") or [])
    if isinstance(node, list):
        return "".join(_inline_text(child) for child in node)
    return ""


def _adf_blocks(node: Any, out: List[Block]) -> None:
    if not isinstance(node, dict):
        return
    kind = node.get("type")
    if kind == "heading":
        out.append(Block("heading", _inline_text(node).strip()))
    elif kind == "paragraph":
        text = _inline_text(node).strip()
        if text:
            out.append(Block("paragraph", text))
    elif kind == "listItem":
        # A list item may hold paragraphs and nested lists; keep its own text as one item.
        own = [c for c in node.get("content") or [] if c.get("type") not in ("bulletList", "orderedList")]
        text = " ".join(_inline_text(c).strip() for c in own).strip()
        if text:
            out.append(Block("item", text))
        for child in node.get("content") or []:
            if child.get("type") in ("bulletList", "orderedList"):
                _adf_blocks(child, out)
    else:
        for child in node.get("content") or []:
            _adf_blocks(child, out)


def _wiki_blocks(text: str) -> List[Block]:
    blocks: List[Block] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if _AC_HEADING.match(line) or _WIKI_HEADING.match(line):
            blocks.append(Block("heading", _WIKI_HEADING.sub("", line).strip()))
        elif _WIKI_ITEM.match(line):
            blocks.append(Block("item", _WIKI_ITEM.sub("", line).strip()))
        else:
            blocks.append(Block("paragraph", line))
    return blocks


def to_blocks(value: Any) -> List[Block]:
    if value is None:
        return []
    if isinstance(value, str):
        return _wiki_blocks(value)
    if isinstance(value, dict):
        blocks: List[Block] = []
        _adf_blocks(value, blocks)
        return blocks
    if isinstance(value, list):
        return [Block("item", str(v).strip()) for v in value if str(v).strip()]
    return [Block("paragraph", str(value))]


def criteria_from_field(value: Any) -> List[str]:
    """Acceptance criteria from a dedicated custom field."""
    blocks = to_blocks(value)
    items = [b.text for b in blocks if b.kind == "item"]
    if items:
        return items
    return [line.strip() for b in blocks for line in b.text.splitlines() if line.strip()]


def split_description(value: Any) -> Tuple[str, List[str]]:
    """(description without the criteria section, criteria under the AC heading)."""
    blocks = to_blocks(value)
    description: List[str] = []
    criteria: List[str] = []
    in_ac = False
    for block in blocks:
        heading_like = block.kind == "heading" or (
            block.kind == "paragraph" and _AC_HEADING.match(block.text)
        )
        if heading_like and _AC_HEADING.match(block.text):
            in_ac = True
            continue
        if in_ac and block.kind == "heading":
            in_ac = False
        if in_ac:
            criteria.extend(line.strip() for line in block.text.splitlines() if line.strip())
        else:
            description.append(block.text)
    return "\n".join(t for t in description if t).strip(), criteria
