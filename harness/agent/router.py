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
    has_password = any(r.get("input_type") == "password" for r in refs)
    has_dialog = any(r.get("in_dialog") for r in refs)
    payment = otp or has_dialog or any(
        word in labels for word in (
            "thu ngân", "nhận cọc", "đặt cọc", "thanh toán", "giao dịch",
            "khay ví", "biên lai", "mã tem", "nguồn ví", "cam kết",
        )
    )
    chamber = any(
        word in labels for word in (
            "bảo quản", "khí áp", "hồ sơ", "bao gói", "ngăn tủ", "quy chế", "tủ kính",
        )
    )
    # Tên cửa thường nhắc đến phòng kế, nên ưu tiên tín hiệu WAI-ARIA và đồ vật của phòng hiện tại.
    if has_password or any(word in labels for word in ("trạm kiểm thẻ", "đăng nhập nhận sách", "mã thành viên")):
        context = "tien_sanh"
    elif visual or any(word in labels for word in ("ngăn thẻ", "bánh số", "hộp khoá", "hộp khóa", "tờ dặn", "đèn bàn", "giá trưng bày")):
        context = "muc_luc"
    elif chamber:
        context = "khi_ap"
    elif payment:
        context = "thu_ngan"
    else:
        context = None

    model = cheapest_chat_model()
    effort = "none"
    failures = int(ctx.get("consecutive_failures") or 0)
    if ctx.get("weak_requested_upgrade") or failures >= 2:
        model, effort = "gemini-3.8-flash", "low"
    elif failures >= 1 or context is None or snapshot.get("alerts"):
        model, effort = "gemini-3.5-flash-lite", "low"
    elif context == "khi_ap":
        model, effort = "gemini-3.1-flash-lite", "none"
    return {
        "model": model,
        "reasoning_effort": effort,
        "max_output_tokens": 768 if effort != "none" else 256,
        "temperature": 0.1,
        "use_visual_decision": visual,
        "send_image": bool(context == "muc_luc" and snapshot.get("alerts") and not visual),
        "context_id": context,
        "subgoal": context or "nhận diện điều khiển của phòng",
        "reason": "đọc ảnh kệ" if visual else "chọn theo điều khiển và lỗi hiện tại",
    }
