"""Mô-đun [1] — Kịch bản Playwright thuần $0 cho Tiền Sảnh & cờ chuyển quyền sang Agent (`harness/pipelines/script_pipeline.py`)."""
from __future__ import annotations

from typing import Any, Mapping


def run_script_pipeline(page: Any, credentials: Mapping[str, Any]) -> dict[str, Any]:
    """Gửi form Tiền Sảnh khi bố cục chuẩn đủ điều khiển duy nhất."""
    required_selectors = ("#member-id", "#member-password", "#booking-ref", "#btn-checkin-submit")
    submit = page.locator(required_selectors[-1])
    try:
        if submit.count() != 1 or not submit.is_visible():
            kiosk = page.get_by_role("button", name="Trạm kiểm thẻ thành viên", exact=True)
            if kiosk.count() == 1 and kiosk.is_visible():
                kiosk.click(timeout=2000)
        controls = [page.locator(selector) for selector in required_selectors]
        if all(control.count() == 1 and control.is_visible() for control in controls):
            for control, key in zip(controls, ("member_id", "password", "booking_code")):
                control.fill(str(credentials[key]), timeout=2000)
            controls[-1].click(timeout=2000)
            return {"ok": True, "passed": True, "error_code": "OK", "fallback_to_agent": True,
                    "detail": "đã gửi form Tiền Sảnh bằng script"}
    except Exception:
        return {"ok": False, "passed": False, "error_code": "EXEC_ERROR", "fallback_to_agent": True,
                "detail": "đọc lại biểu mẫu sau khi thao tác script không hoàn tất"}
    return {"ok": False, "passed": False, "error_code": "NOT_FOUND", "fallback_to_agent": True,
            "detail": "biểu mẫu hiện tại cần Agent đọc nhãn"}
