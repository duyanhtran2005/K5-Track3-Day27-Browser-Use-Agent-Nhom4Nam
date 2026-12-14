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
    if tag == "route_and_tools" and isinstance(obj, dict) and not obj.get("vision_shelf_result"):
        return re.sub(pattern + r"\s*", "", text, count=1, flags=re.DOTALL)
    if tag == "verified_facts":
        entries = obj.values() if isinstance(obj, dict) else (obj if isinstance(obj, list) else [])
        slim = {
            str(e.get("key", "")): e.get("value")
            for e in entries
            if isinstance(e, dict) and e.get("status") in ("verified_active", "verified") and e.get("key")
        }
        if not slim:
            return re.sub(pattern + r"\s*", "", text, count=1, flags=re.DOTALL)
        compact = json.dumps(slim, ensure_ascii=False, separators=(",", ":"))
    elif tag == "progress_log" and isinstance(obj, dict):
        compact_log: dict[str, Any] = {
            "rooms_completed": obj.get("rooms_completed") or [],
        }
        ev = {k: v for k, v in (obj.get("page_events") or {}).items() if v}
        if ev:
            compact_log["page_events"] = ev
        recent = (obj.get("tried_actions_log") or [])[-2:]
        if recent:
            compact_log["recent"] = [
                {"name": a.get("name"), "ok": a.get("ok"), "err": a.get("error_code")}
                for a in recent if isinstance(a, dict)
            ]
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
    if isinstance(obj, list):
        filtered = [
            r for r in obj
            if not (
                isinstance(r, dict)
                and r.get("role") == "button"
                and re.search(r"^(?:cửa|cổng)\b.*(?:đang kho[áa]|kho[áa] từ)", str(r.get("name") or ""), re.IGNORECASE)
            )
        ]
        obj = filtered or obj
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
    if len(lines) <= 4:
        return text
    return text[:idx + len(marker)] + "\n".join(lines[-4:]) + text[end:]


def compress_context(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    default_prompt: str,
) -> str:
    """Nén JSON, loại bỏ ref cửa khóa & lịch sử cũ; giữ đủ bằng chứng và ref hiện tại."""
    out = default_prompt.strip()
    context_id = route.get("context_id")
    has_combo = any(r.get("role") == "combobox" for r in (snapshot.get("refs") or []))
    if context_id == "khi_ap" and has_combo and not snapshot.get("alerts"):
        # Khi đã mở Trạm điều khiển Khí Áp, Hồ sơ & Quy chế đã nằm trong <room_context>; bỏ khối không cần thiết.
        for drop_tag in ("delegation", "progress_log", "verified_facts", "unverified_hypotheses", "route_and_tools"):
            out = re.sub(rf"<{drop_tag}>.*?</{drop_tag}>\s*", "", out, count=1, flags=re.DOTALL)
        out = re.sub(r"visible_text:\n.*?(?=\ninteractive_refs:\n)", "", out, count=1, flags=re.DOTALL)
    else:
        for tag in ("delegation", "progress_log", "verified_facts", "unverified_hypotheses", "route_and_tools"):
            out = _minify_json_block(out, tag)
    out = _minify_interactive_refs(out)
    out = _trim_room_history(out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip() or default_prompt.strip()
