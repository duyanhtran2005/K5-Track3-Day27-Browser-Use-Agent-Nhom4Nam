"""Mô-đun [8] — Thực thi trình duyệt an toàn & đối soát kết cục Sổ giao dịch 5 cột (`harness/agent/browser_tools.py`)."""
from __future__ import annotations

from typing import Any, Callable, Mapping

from harness.runtime.agent_dom import ref_handle, ref_state
from .payment_facts import fact_value
from harness.runtime.memory_schema import values_match
from harness.runtime.types import Action, ExecuteResult, RefItem, Snapshot, StepContext, SubmitDecision


def _find_ref(snapshot: Snapshot, ref: str) -> RefItem | None:
    return next((r for r in (snapshot.get("refs") or []) if r.get("ref") == ref), None)


def execute_action(page: Any, snapshot: Snapshot, action: Action) -> ExecuteResult:
    """Phân giải vùng chứa và kiểm lại vân tay trước khi thao tác."""
    act_type = action.get("type")
    if act_type == "navigate":
        page.goto(str(action.get("url", "")), wait_until="load")
        return {"ok": True, "error_code": "OK", "need_reobserve": True, "detail": "đã điều hướng"}

    ref = str(action.get("ref") or "")
    item = _find_ref(snapshot, ref)

    if item is None:
        return {"ok": False, "error_code": "NOT_FOUND", "need_reobserve": True, "detail": "quan sát lại mục tiêu"}
    matches = [r for r in snapshot.get("refs", []) if
               (r.get("name"), r.get("role")) == (item.get("name"), item.get("role"))]
    if len(matches) > 1:
        in_region = [r for r in matches if action.get("region") and r.get("region") == action["region"]]
        if len(in_region) != 1:
            return {"ok": False, "error_code": "AMBIGUOUS_TARGET", "need_reobserve": True,
                    "detail": "chọn vùng theo legend"}
        item = in_region[0]
        ref = item["ref"]
    st = ref_state(page, ref)
    if not st.get("connected") or st.get("fingerprint") != item.get("fingerprint"):
        return {"ok": False, "error_code": "STALE_REF", "need_reobserve": True,
                "detail": "phần tử đã đổi sau khi quan sát"}
    if float(item.get("opacity", 1.0)) < 0.05:
        return {"ok": False, "error_code": "HIDDEN_TARGET", "need_reobserve": True, "detail": "phần tử ẩn"}

    el = ref_handle(page, ref)
    if el is None:
        return {
            "ok": False,
            "error_code": "STALE_REF",
            "need_reobserve": True,
            "detail": f"ref {ref} không còn trên trang",
        }
    try:
        if act_type == "fill_ref":
            el.fill(str(action.get("value", "")), timeout=3000)
        elif act_type == "select_ref":
            el.select_option(label=str(action.get("value", "")), timeout=3000)
        elif act_type == "check_ref":
            el.check(timeout=3000)
        elif act_type == "click_ref":
            el.click(timeout=3000)
        else:
            return {"ok": False, "error_code": "UNSUPPORTED_ACTION", "need_reobserve": True, "detail": str(act_type)}
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "error_code": "EXEC_ERROR",
            "need_reobserve": True,
            "detail": str(e).splitlines()[0][:160],
        }
    return {"ok": True, "error_code": "OK", "need_reobserve": False, "detail": "đã thực thi"}


def verify_outcome(
    snapshot: Snapshot,
    ctx: StepContext,
    tools: Mapping[str, Callable[..., Any]],
) -> SubmitDecision:
    """Đối soát đủ năm cột trước khi cho phép tiếp tục xác thực."""
    if any(r.get("autocomplete") == "one-time-code" for r in snapshot.get("refs", [])):
        return {"category": "AUTH_HANDOFF_REQUIRED", "decision": "REQUIRE_HANDOFF",
                "reason": "đã hiện ô xác thực của chủ thẻ"}

    banner_parts = [str(a).strip() for a in (snapshot.get("alerts") or []) if str(a).strip()]
    last_banner = str(ctx.get("last_banner") or "").strip()
    if last_banner and last_banner not in banner_parts:
        banner_parts.append(last_banner)
    banner = " \n".join(banner_parts)
    triage = tools["triage"](banner)
    category = triage.get("category") if isinstance(triage, Mapping) else triage
    decisions = {
        "AUTH_HANDOFF_REQUIRED": "REQUIRE_HANDOFF",
        "FIXABLE_FORM_ERROR": "FIX_FORM_AND_RESUBMIT",
        "TRANSIENT_NOT_ACCEPTED": "RETRY_SUBMIT_ONCE",
    }
    if category in decisions:
        return {"category": category, "decision": decisions[category], "reason": "phân loại phản hồi hiện tại"}
    if category != "AMBIGUOUS_COMMIT":
        return {"category": "UNKNOWN", "decision": "ABORT_ERROR", "reason": "chưa rõ trạng thái giao dịch"}

    memory = ctx.get("memory") or {}
    order = str((ctx.get("trusted") or {}).get("booking_code") or "").strip()
    expected = {column: fact_value(memory, field) for column, field in
                (("stamp", "artifact_stamp"), ("receiver", "receiver"), ("amount", "amount"))}
    if not order or not all(expected.values()):
        return {"category": category, "decision": "ABORT_ERROR", "reason": "thiếu dữ kiện đối soát"}
    try:
        rows = tools["read_orders"]()
    except Exception:
        return {"category": category, "decision": "ABORT_ERROR", "reason": "không đọc được Sổ giao dịch"}
    matches = [row for row in rows if str(row.get("order_ref") or "").strip() == order
               and all(values_match(row.get(column), value) for column, value in expected.items())]
    paid = sum(str(row.get("status") or "").strip().upper() == "PAID" for row in matches)
    if paid == 1:
        decision, reason = "PROCEED_TO_OTP", "có đúng một dòng PAID khớp đủ năm cột"
    elif paid or any(str(row.get("status") or "").strip().upper() != "FAILED" for row in matches):
        decision, reason = "ABORT_ERROR", "Sổ có dòng trùng hoặc giao dịch chưa ngã ngũ"
    else:
        decision, reason = "RETRY_SUBMIT_ONCE", "Sổ chưa có dòng PAID khớp"
    return {"category": category, "decision": decision, "reason": reason}
