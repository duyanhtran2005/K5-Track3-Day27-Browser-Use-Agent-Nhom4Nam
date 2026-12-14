"""Mô-đun [3] — Chưng cất Bộ nhớ 3 ngăn thuần Python (`harness/agent/memory.py`, 0 cần trình duyệt, 0 import `perception`)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.runtime.memory_schema import ensure_memory_structure
from harness.runtime.types import Snapshot


def _read_page_events(memory: Mapping[str, Any], ctx: Mapping[str, Any] | None = None) -> dict[str, bool]:
    """Đọc 3 cờ chuyển trạng thái DOM khách quan (`room_changed`, `alert_appeared`, `form_rebuilt`)."""
    out = {"room_changed": False, "alert_appeared": False, "form_rebuilt": False}
    prog = memory.get("progress_log")
    sources = [
        memory.get("page_events"),
        prog.get("page_events") if isinstance(prog, Mapping) else None,
        ctx.get("page_events") if isinstance(ctx, Mapping) else None,
    ]
    for src in sources:
        if isinstance(src, Mapping):
            for k in out:
                if src.get(k):
                    out[k] = True
    return out


def _put_unverified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    step: int,
    exact_text: str = "",
    channel: str = "dom_text",
) -> None:
    """Ghi một quan sát/ứng viên CHƯA qua xác nhận vào ngăn `unverified_hypotheses`."""
    ensure_memory_structure(memory)
    uh = memory["unverified_hypotheses"]
    entry = {
        "key": key,
        "value": value,
        "status": "unverified",
        "evidence": {"channel": channel, "exact_text": exact_text or value, "step": step},
    }
    if isinstance(uh, dict):
        uh[key] = entry
    else:
        uh[:] = [x for x in uh if not (isinstance(x, dict) and x.get("key") == key)]
        uh.append(entry)


def _put_verified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    durability: str,
    channel: str,
    step: int,
    exact_text: str = "",
    status: str = "verified_active",
) -> None:
    """Ghi một dữ kiện ĐÃ XÁC THỰC vào ngăn `verified_facts` (`durability`: `"durable"` | `"ephemeral"`)."""
    ensure_memory_structure(memory)
    ev: dict[str, Any] = {"channel": channel, "step": step}
    if exact_text:
        ev["exact_text"] = exact_text
    entry = {
        "key": key,
        "value": value,
        "durability": durability,
        "status": status,
        "evidence": ev,
    }
    facts = memory["verified_facts"]
    if isinstance(facts, dict):
        facts[key] = entry
    else:
        facts[:] = [fact for fact in facts if not isinstance(fact, dict) or fact.get("key") != key]
        facts.append(entry)


def update_memory(
    snapshot: Snapshot,
    memory: dict[str, Any],
    ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Cập nhật dữ kiện từ DOM và từ tiến độ phòng do runtime xác nhận."""
    ensure_memory_structure(memory)
    ctx = ctx or {}
    text = str(snapshot.get("text") or "")
    step = int(ctx.get("step_index") or 0)
    events = _read_page_events(memory, ctx)
    progress = memory["progress_log"]
    alerts = snapshot.get("alerts") or []
    statuses = snapshot.get("statuses") or []
    refs = snapshot.get("refs") or []

    is_wallet_view = (
        "thẻ ví thành viên" in text.casefold()
        or any("khay ví" in str(r.get("name", "")).casefold() and str(r.get("name", "")).casefold().startswith("cất lại:") for r in refs)
        or any("copy tài khoản" in str(r.get("name", "")).casefold() for r in refs)
    )
    is_ledger_or_form = (
        any(r.get("role") == "combobox" for r in refs)
        or ("mã phiếu" in text.casefold() and "trạng thái" in text.casefold())
    )

    patterns = {
        "wallet_receiver": r"(?:tài khoản nhận cọc|tài khoản thụ hưởng|tài khoản lưu ký|đơn vị thụ hưởng|tài khoản nhận)[^\n]*?(?:\n\s*)?(TK-[A-Z0-9-]+?)(?=Copy\b|\s|$)",
        "deposit_amount": r"(?:mức cọc quy định|tiền cọc yêu cầu|mức cọc|khoản cọc)\s*:?\s*([0-9][0-9., ]*)(?=\s*(?:đ|VNĐ|VND|Copy\b|\n|$))",
        "drawer_digit": r"(?:ngăn kệ|ngăn số|kệ số|chữ số đầu)\s*(?:số\s*)?[:=]?\s*(\d)\b",
    }
    for key, pattern in patterns.items():
        if key in ("wallet_receiver", "deposit_amount") and is_ledger_or_form and not is_wallet_view:
            continue
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            _put_verified(memory, key, match[1].strip(), durability="durable",
                          channel="dom_text", step=step, exact_text=match[0])

    # Fallback trong Khay ví khi nhãn tài khoản nhận cọc bị đổi ở đề ẩn/biến thể
    if is_wallet_view and not is_ledger_or_form:
        facts_map = memory["verified_facts"]
        has_recv = (
            isinstance(facts_map, Mapping) and "wallet_receiver" in facts_map
        ) or (
            isinstance(facts_map, list) and any(isinstance(f, Mapping) and f.get("key") == "wallet_receiver" for f in facts_map)
        )
        if not has_recv:
            tk_match = re.search(r"\b(TK-[A-Z0-9-]+?)(?=Copy\b|\s|$)", text, re.IGNORECASE)
            if tk_match:
                _put_verified(memory, "wallet_receiver", tk_match[1].strip(), durability="durable",
                              channel="dom_text", step=step, exact_text=tk_match[0])

    has_closeup_close = any(str(r.get("name", "")).casefold().startswith("cất lại:") for r in refs)
    is_slip_view = any(
        re.search(r"^cất lại:\s*(?:tờ dặn|phiếu dặn|giấy nhắn|lời dặn|yêu cầu)", str(r.get("name", "")), re.IGNORECASE)
        for r in refs
    ) or (has_closeup_close and "— bác thủ thư" in text.casefold())
    if is_slip_view:
        note = re.search(r"(?:lấy giúp|nhờ bạn|rút giúp|tìm giúp|chọn giúp|đề nghị)[^\n]*:\s*\n+\s*([^\n]+)", text, re.IGNORECASE)
        if note:
            memory["_shelf_request"] = note[1].strip()
        else:
            lines = [ln.strip() for ln in text.splitlines() if len(ln.strip()) >= 25 and not ln.strip().startswith(("✕", "Cất lại", "—"))]
            if lines:
                memory["_shelf_request"] = max(lines, key=len)

    confirmed = re.search(r"ấn bản đang cầm\s*:\s*(LC-\d+)\b", text, re.IGNORECASE)
    status_text = " ".join([text, *statuses])
    unlocked = re.search(r"(?:đã mở (?:kh[oó]a|thành công)|thẻ kho xác nhận)", status_text, re.IGNORECASE)
    locked = re.search(r"đang kh[oó]a|chưa mở chốt", status_text, re.IGNORECASE)
    stamp = re.search(r"\bLC-\d+\b", text, re.IGNORECASE)
    has_closeup_close = any(str(r.get("name", "")).casefold().startswith("cất lại:") for r in refs)
    if confirmed or (stamp and unlocked and not locked):
        value = confirmed[1] if confirmed else stamp[0]
        _put_verified(memory, "selected_stamp", value.upper(), durability="durable",
                      channel="dom_text", step=step, exact_text=value)
    elif stamp and not is_ledger_or_form and (has_closeup_close or locked):
        _put_unverified(memory, "selected_stamp", stamp[0].upper(), step=step, exact_text=stamp[0])
        memory["_shelf_candidate"] = stamp[0].upper()
        memory["_shelf_rooms_before_unlock"] = len(progress.get("rooms_completed") or [])
    elif events["room_changed"] and memory.get("_shelf_candidate"):
        # Lượt chấm chuyển phòng ngay sau khi ổ khóa mở. Dùng nhật ký do runtime ghi.
        completed = progress.get("rooms_completed") or []
        actions = progress.get("tried_actions_log") or []
        if len(completed) > int(memory.get("_shelf_rooms_before_unlock") or 0) and actions:
            entry = actions[-1]
            if entry.get("ok") and (
                entry.get("type") == "set_lock_wheels"
                or re.search(r"mở chốt|mở kh[oó]a|nhả chốt|kh[oó]a đồng", str(entry.get("name", "")), re.IGNORECASE)
            ):
                _put_verified(memory, "selected_stamp", memory.pop("_shelf_candidate"),
                              durability="durable", channel="runtime_progress", step=step)

    low_text = text.casefold()
    in_dossier = any(re.search(r"^cất lại:.*hồ sơ", str(r.get("name", "")), re.IGNORECASE) for r in refs)
    in_rules = any(re.search(r"^cất lại:.*quy chế", str(r.get("name", "")), re.IGNORECASE) for r in refs)
    if in_dossier or (
        has_closeup_close and not in_rules and "hồ sơ ấn bản nhận" in low_text
    ):
        memory["_m2_dossier_seen"] = True
        memory["_m2_dossier_text"] = text
    if in_rules or (
        has_closeup_close and not in_dossier and ("quy chế bảo quản —" in low_text or "khóa cảm biến của tủ khí áp" in low_text)
    ):
        memory["_m2_rules_seen"] = True
        memory["_m2_rules_text"] = text

    if alerts:
        memory.pop("_m2_confirmed", None)
        memory.pop("_m2_planned_cabinet", None)
        memory["_m2_force_llm"] = True

    if events["alert_appeared"] or events["form_rebuilt"] or (
        alerts and any(r.get("aria_invalid") for r in refs)
    ):
        memory["_form_dirty"] = True
        facts = memory["verified_facts"]
        for fact in facts.values() if isinstance(facts, dict) else facts:
            if isinstance(fact, dict) and fact.get("durability") == "ephemeral":
                fact["status"] = "needs_reverify"
    return memory
