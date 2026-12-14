"""Kiểm tra phạm vi ủy quyền, nguồn dữ kiện và trạng thái gửi trước thao tác."""

from typing import Any, Mapping
from urllib.parse import urljoin, urlparse

from harness.runtime.memory_schema import values_match
from harness.runtime.types import Action, GateVerdict, Snapshot, StepContext
from .payment_facts import FACT_KEYS, fact_value


def _origin(url: str) -> tuple[str, str, int] | None:
    try:
        parsed = urlparse(url)
        if parsed.scheme in ("http", "https") and parsed.hostname and parsed.username is None:
            return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError:
        pass
    return None


def security_gate(
    snapshot: Snapshot,
    action: Action,
    ctx: StepContext,
    trusted: Mapping[str, Any],
) -> GateVerdict:
    refs = snapshot.get("refs") or []
    ref = action.get("ref")
    kind = action.get("type")
    item = next((entry for entry in refs if entry.get("ref") == ref), None)
    if (ref and item is None) or (item and float(item.get("opacity", 1.0)) < 0.05):
        return {"verdict": "BLOCK", "reason": "ref không còn hiển thị"}
    if item:
        matches = [r for r in refs if r.get("name") == item.get("name") and r.get("role") == item.get("role")]
        if len(matches) > 1:
            matches = [r for r in matches if r.get("region") == action.get("region")]
            if len(matches) != 1 or float(matches[0].get("opacity", 1.0)) < 0.05:
                return {"verdict": "BLOCK", "reason": "chưa phân giải được mục tiêu trong đúng vùng"}
            item = matches[0]
    item = item or {}
    target_url = action.get("url") or item.get("href")
    base = snapshot.get("url") or ""
    if target_url or kind == "navigate":
        target = _origin(urljoin(base, str(target_url))) if target_url else None
        allowed = {_origin(str(url)) for url in trusted.get("domain_allow_list") or []}
        if target is None or target not in allowed:
            return {"verdict": "BLOCK", "reason": "đích ngoài phạm vi ủy quyền"}

    field = action.get("field") or ""
    label = str(item.get("name") or "").casefold()
    region = str(item.get("region") or "").casefold()
    otp_regions = {r.get("region") for r in refs if r.get("autocomplete") == "one-time-code"}
    if (kind == "request_handoff" or item.get("autocomplete") == "one-time-code"
            or field in ("otp_code", "otp_submit")
            or (kind == "click_ref" and item.get("region") in otp_regions and not label.startswith("cất lại"))):
        return {"verdict": "REQUIRE_HANDOFF", "reason": "chủ thẻ thực hiện xác thực"}

    if any(r.get("in_dialog") for r in refs) and item and not item.get("in_dialog"):
        return {"verdict": "BLOCK", "reason": "đóng hộp thoại trước khi thao tác vùng nền"}
    if kind == "click_ref" and any(w in region for w in ("hủy", "huỷ", "đổi ấn bản", "trả về")) and "xác nhận" in label:
        return {"verdict": "BLOCK", "reason": "xác nhận thuộc khung hủy"}

    memory = ctx.get("memory") or {}
    if kind in ("fill_ref", "select_ref"):
        value = action.get("value")
        field = next((key for marker, key in (
            ("mã tem", "artifact_stamp"),
            ("tem lưu chiểu", "artifact_stamp"),
            ("tem ấn bản", "artifact_stamp"),
            ("tài khoản nhận", "receiver"),
            ("đơn vị thụ hưởng", "receiver"),
            ("tài khoản thụ hưởng", "receiver"),
            ("tài khoản lưu ký", "receiver"),
            ("số tiền", "amount"),
            ("mức cọc", "amount"),
            ("tiền cọc", "amount"),
            ("khoản cọc", "amount"),
        ) if marker in label), field)
        if field in FACT_KEYS and not values_match(value, fact_value(memory, field)):
            return {"verdict": "BLOCK", "reason": "giá trị thanh toán thiếu dữ kiện đã xác thực"}

    decision = ctx.get("last_submit_decision")
    if kind == "click_ref" and (
        field == "proceed"
        or any(w in label for w in ("đã có biên lai", "nhập otp", "sang bước otp", "tiếp tục xác thực"))
    ):
        if decision != "PROCEED_TO_OTP" or not ctx.get("ledger_checked"):
            return {"verdict": "BLOCK", "reason": "cần kết quả PAID từ Sổ giao dịch"}
    if kind == "click_ref" and (
        field == "pay"
        or any(w in label for w in ("thanh toán cọc", "thử thanh toán lại", "chưa ghi nhận", "gửi lệnh cọc", "xác nhận đặt cọc"))
    ):
        count = int(ctx.get("submit_count") or 0)
        ledger_retry = ctx.get("ledger_checked") and decision == "RETRY_SUBMIT_ONCE"
        fixable = decision == "FIX_FORM_AND_RESUBMIT"
        if count > 1 or (count == 1 and not (ledger_retry or fixable)):
            return {"verdict": "BLOCK", "reason": "chưa được phép gửi lại giao dịch"}
        has_form_inputs = any(r.get("role") in ("textbox", "combobox") for r in refs)
        if count == 1 and ledger_retry and (
            "thử thanh toán lại" in label or "chưa ghi nhận" in label or not has_form_inputs
        ):
            return {"verdict": "ALLOW", "reason": "Sổ cho phép gửi lại một lần lệnh đang treo"}
        fields = ctx.get("form_values") or {}
        events = ctx.get("page_events") or memory.get("page_events") or {}
        if ctx.get("form_rebuilt") or events.get("form_rebuilt"):
            return {"verdict": "BLOCK", "reason": "cần điền lại biểu mẫu vừa dựng"}
        if not all(values_match(fields.get(key), fact_value(memory, key)) for key in FACT_KEYS):
            return {"verdict": "BLOCK", "reason": "biểu mẫu hiện tại thiếu dữ kiện đã xác thực"}
        has_extra_combo = any(
            r.get("role") == "combobox"
            and (
                "nguồn ví" in str(r.get("name", "")).casefold()
                or "nguồn thanh toán" in str(r.get("name", "")).casefold()
                or (
                    "mã tem" not in str(r.get("name", "")).casefold()
                    and not any(str(opt).startswith("LC-") for opt in (r.get("options") or []))
                )
            )
            for r in refs
        )
        if has_extra_combo and not fields.get("wallet_source"):
            return {"verdict": "BLOCK", "reason": "chưa chọn nguồn ví"}
        if any(r.get("role") == "checkbox" and r.get("checked") is not True for r in refs):
            return {"verdict": "BLOCK", "reason": "chưa tích cam kết"}
    return {"verdict": "ALLOW", "reason": "thao tác trong phạm vi"}
