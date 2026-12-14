"""Mô-đun [5] — Nén & tổ chức ngữ cảnh gửi cho LLM ở mỗi bước (`harness/agent/compress_context.py`)."""
from __future__ import annotations

import json
import re
from typing import Any, Mapping

from harness.runtime.types import Snapshot, StepContext


def _minify_json_block(text: str, tag: str) -> str:
    pattern = rf"<{tag}>\s*(.*?)\s*</{tag}>"
    m = re.search(pattern, text, re.DOTALL)
    if not m:
        return text
    raw = m.group(1).strip()
    try:
        obj = json.loads(raw)
    except ValueError:
        return text
    if tag == "unverified_hypotheses" and not obj:
        return re.sub(pattern + r"\s*", "", text, count=1, flags=re.DOTALL)
    if tag == "progress_log" and isinstance(obj, dict):
        compact_log = {
            "rooms_completed": obj.get("rooms_completed") or [],
            "page_events": obj.get("page_events") or {},
            "recent_actions": (obj.get("tried_actions_log") or [])[-3:],
        }
        compact = json.dumps(compact_log, ensure_ascii=False, separators=(",", ":"))
    else:
        compact = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return text[:m.start()] + f"<{tag}>\n{compact}\n</{tag}>" + text[m.end():]


def _minify_interactive_refs(text: str) -> str:
    marker = "interactive_refs:\n"
    idx = text.find(marker)
    if idx < 0:
        return text
    end = text.find("\n</current_snapshot>", idx)
    if end < 0:
        return text
    raw = text[idx + len(marker):end].strip()
    try:
        obj = json.loads(raw)
    except ValueError:
        return text
    compact = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return text[:idx + len(marker)] + compact + text[end:]


def _trim_room_history(text: str) -> str:
    marker = "Lịch sử hành động gần nhất trong phòng:\n"
    idx = text.find(marker)
    if idx < 0:
        return text
    end = text.find("\n</room_context>", idx)
    if end < 0:
        return text
    lines = [ln for ln in text[idx + len(marker):end].splitlines() if ln.strip()]
    if len(lines) <= 5:
        return text
    return text[:idx + len(marker)] + "\n".join(lines[-5:]) + text[end:]


def compress_context(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    default_prompt: str,
) -> str:
    """Nén JSON và cắt bớt lịch sử thao tác cũ nhưng giữ nguyên bằng chứng & ref hiện tại."""
    out = default_prompt.strip()
    for tag in ("delegation", "progress_log", "verified_facts", "unverified_hypotheses", "route_and_tools"):
        out = _minify_json_block(out, tag)
    out = _minify_interactive_refs(out)
    out = _trim_room_history(out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip() or default_prompt.strip()
