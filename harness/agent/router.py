"""Mô-đun [4] — Định tuyến 5 model Gemini, cắt khối `SKILL.md` & bật thị giác kệ ảnh (`harness/agent/router.py`)."""
from __future__ import annotations

from harness.runtime.models_catalog import cheapest_chat_model
from harness.runtime.types import ModelRoute, Snapshot, StepContext


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    """Chọn bậc suy luận và khối quy trình từ các điều khiển đang hiển thị."""
    refs = snapshot.get("refs") or []
    labels = " ".join(f"{r.get('name', '')} {r.get('region', '')}" for r in refs
                      if not str(r.get("name") or "").casefold().startswith(("cửa ", "cổng "))).casefold()
    visual = sum(r.get("role") == "img" and float(r.get("opacity", 1.0)) >= 0.05 for r in refs) == 6
    otp = any(r.get("autocomplete") == "one-time-code" for r in refs)
    payment = otp or any(word in labels for word in ("thu ngân", "nhận cọc", "thanh toán", "giao dịch"))
    chamber = any(word in labels for word in ("bảo quản", "khí áp", "hồ sơ ấn bản", "bao gói"))
    # Tên cửa thường nhắc đến phòng kế, nên ưu tiên các vật và điều khiển của phòng hiện tại.
    if any(word in labels for word in ("trạm kiểm thẻ", "đăng nhập nhận sách")):
        context = "tien_sanh"
    elif visual or any(word in labels for word in ("ngăn thẻ", "bánh số", "hộp khoá đồng", "hộp khóa đồng")):
        context = "muc_luc"
    elif chamber:
        context = "khi_ap"
    elif payment:
        context = "thu_ngan"
    else:
        context = None

    model = cheapest_chat_model()
    effort = "none"
    if ctx.get("weak_requested_upgrade") or int(ctx.get("consecutive_failures") or 0) >= 2:
        model, effort = "gemini-3.8-flash", "low"
    elif context in ("khi_ap", "thu_ngan") or snapshot.get("alerts"):
        model, effort = "gemini-3.5-flash-lite", "low"
    return {
        "model": model,
        "reasoning_effort": effort,
        "max_output_tokens": 768,
        "temperature": 0.1,
        "use_visual_decision": visual,
        "send_image": False,  # Công cụ đọc kệ nhận ảnh vật phẩm từ runtime.
        "context_id": context,
        "subgoal": context or "nhận diện điều khiển của phòng",
        "reason": "đọc ảnh kệ" if visual else "chọn theo điều khiển và lỗi hiện tại",
    }
