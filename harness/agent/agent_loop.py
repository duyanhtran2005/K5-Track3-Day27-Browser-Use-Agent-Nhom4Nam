"""Mô-đun [6] — Vòng suy luận 1 bước gọi LLM thật có đo lường (`harness/agent/agent_loop.py`)."""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Mapping

from harness.runtime.types import Snapshot, StepContext


def _shelf_slot(user_text: str) -> str:
    """Đọc kết quả do runtime ghi trong khối định tuyến trước phần DOM."""
    before_dom = user_text.split("\n<room_context>", 1)[0]
    block = re.search(r"^<route_and_tools>\s*(.*?)\s*</route_and_tools>$", before_dom, re.MULTILINE | re.DOTALL)
    if not block:
        return ""
    try:
        result = json.loads(block[1]).get("vision_shelf_result", "")
    except (ValueError, AttributeError):
        return ""
    slot = re.match(r"SLOT_(\d+)\b", str(result))
    return slot[1] if slot else ""


def _shelf_action(snapshot: Snapshot, ctx: StepContext, user_text: str, visual: bool) -> dict[str, Any] | None:
    refs = [
        r for r in snapshot.get("refs", [])
        if r.get("role") == "button" and float(r.get("opacity", 1.0)) >= 0.05
    ]

    def click(pattern: str, reason: str) -> dict[str, Any] | None:
        buttons = [r for r in refs if re.search(pattern, r.get("name", ""), re.IGNORECASE)]
        return {"type": "click_ref", "ref": buttons[0]["ref"], "reason": reason} if len(buttons) == 1 else None

    memory = ctx.get("memory") or {}
    facts = memory.get("verified_facts") or {}
    drawer = (facts.get("drawer_digit") or {}) if isinstance(facts, Mapping) else {}
    digit = str(drawer.get("value") or "")
    stamp = str(memory.get("_shelf_candidate") or "")
    close = click(r"^cất lại:", "đóng cận cảnh đã đọc")
    slot = _shelf_slot(user_text)

    if re.fullmatch(r"\d", digit) and re.fullmatch(r"LC-\d{2}", stamp) and slot:
        if click(r"^mở chốt", "mở chốt"):
            log = (memory.get("progress_log") or {}).get("tried_actions_log") or []
            if log and snapshot.get("alerts") and str(log[-1].get("name") or "").casefold().startswith("mở chốt"):
                return {"type": "done", "reason": "ổ khóa đã từ chối tổ hợp từ ấn bản được nhận diện"}
            return {"type": "set_lock_wheels", "code": digit + stamp[-2:], "reason": "dùng số ngăn kệ và mã trên gáy"}
        return close or click(r"^hộp kh(?:óa|oá|oa) đồng", "mở hộp khóa để nhập tổ hợp đã đọc")

    if not memory.get("_shelf_request") and not slot:
        if any(r.get("name", "").casefold().startswith("cất lại: tờ dặn") for r in refs):
            return None
        return close or click(r"^tờ dặn", "đọc mô tả bìa trước khi dùng thị giác")
    if not digit:
        return click(r"^kéo ngăn thẻ", "đọc chữ số đầu trên thẻ") or close or click(
            r"^ngăn thẻ", "mở ngăn để đọc chữ số đầu"
        )
    if close:
        return close
    if not visual:
        if any(re.search(r"vị trí \d+$", r.get("name", "")) for r in refs):
            return None
        return click(r"^đèn .*giật dây", "bật đèn để hiện ảnh kệ")
    if slot:
        return click(rf"^(?:chọn|rút) .*vị trí {slot}$", "mở ấn bản mà công cụ thị giác đã chọn")
    query = str(memory["_shelf_request"])
    return {"type": "visual_triage_shelf", "query": query, "reason": "đối chiếu sáu bìa với tờ dặn"}


def run_agent_step(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    llm_tools: Mapping[str, Callable[..., Any]],
) -> dict[str, Any] | None:
    """Bàn giao xác thực ngay; các bước còn lại dùng một lượt chat có đo chi phí."""
    otp_refs = [ref for ref in snapshot.get("refs", [])
                if ref.get("autocomplete") == "one-time-code"]
    if len(otp_refs) == 1:
        return {"type": "request_handoff", "ref": otp_refs[0]["ref"],
                "reason": "đã tới bước xác thực của chủ thẻ"}
    user_text = str(ctx.get("compressed_prompt") or "")
    if route.get("context_id") == "muc_luc":
        shelf_action = _shelf_action(snapshot, ctx, user_text, bool(route.get("use_visual_decision")))
        if shelf_action is not None:
            return shelf_action
    sys_p = llm_tools["compose_system_prompt"](route.get("context_id"))
    send_img = bool(route.get("send_image", False) and not route.get("use_visual_decision", False))
    resp = llm_tools["call_chat"](
        system_prompt=sys_p,
        user_text=user_text,
        model=str(route.get("model") or ""),
        reasoning_effort=str(route.get("reasoning_effort") or "default"),
        max_output_tokens=route.get("max_output_tokens"),
        temperature=route.get("temperature"),
        send_image=send_img,
    )
    parsed = resp.get("parsed") if isinstance(resp, Mapping) else None
    return dict(parsed) if isinstance(parsed, Mapping) else None
