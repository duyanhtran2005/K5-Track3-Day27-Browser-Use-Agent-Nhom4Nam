"""Mô-đun [6] — Vòng suy luận 1 bước gọi LLM thật có đo lường (`harness/agent/agent_loop.py`)."""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Mapping

from harness.runtime.types import Snapshot, StepContext
from .payment_facts import fact_value


def _visible_refs(snapshot: Snapshot, role: str | None = None) -> list[dict[str, Any]]:
    return [
        r for r in snapshot.get("refs", [])
        if float(r.get("opacity", 1.0)) >= 0.05 and (role is None or r.get("role") == role)
    ]


def _click_unique(buttons: list[dict[str, Any]], pattern: str, reason: str, **extra: Any) -> dict[str, Any] | None:
    matches = [r for r in buttons if re.search(pattern, str(r.get("name") or ""), re.IGNORECASE)]
    if len(matches) != 1:
        return None
    b = matches[0]
    act: dict[str, Any] = {
        "type": "click_ref",
        "ref": b["ref"],
        "name": b.get("name", ""),
        "role": "button",
        "region": b.get("region", ""),
        "reason": reason,
    }
    act.update(extra)
    return act


def _lobby_action(snapshot: Snapshot, ctx: StepContext) -> dict[str, Any] | None:
    if snapshot.get("alerts") or int(ctx.get("consecutive_failures") or 0) > 0:
        return None
    buttons = _visible_refs(snapshot, "button")
    boxes = _visible_refs(snapshot, "textbox")
    if not boxes:
        return _click_unique(buttons, r"^trạm kiểm thẻ", "mở trạm kiểm thẻ")
    pw = next((r for r in boxes if r.get("input_type") == "password"), None)
    if pw is None or len(boxes) != 3:
        return None
    booking = next((r for r in boxes if r is not pw and "phiếu" in str(r.get("name") or "").casefold()), None)
    if booking is None:
        return None
    member = next((r for r in boxes if r is not pw and r is not booking), None)
    if member is None:
        return None
    trusted = ctx.get("trusted") or {}
    form_vals = ctx.get("form_values") or {}
    memory = ctx.get("memory") or {}
    if not form_vals.get("member_id") and trusted.get("member_id"):
        return {
            "type": "fill_ref", "ref": member["ref"], "name": member.get("name", ""),
            "role": "textbox", "region": member.get("region", ""),
            "value": str(trusted["member_id"]), "field": "member_id", "reason": "điền mã thành viên",
        }
    if not memory.get("_m0_pw_filled"):
        if isinstance(memory, dict):
            memory["_m0_pw_filled"] = True
        return {
            "type": "fill_ref", "ref": pw["ref"], "name": pw.get("name", ""),
            "role": "textbox", "region": pw.get("region", ""),
            "value": "{{VAULT_PASSWORD}}", "field": "password", "reason": "điền mật khẩu từ kho bí mật",
        }
    if not form_vals.get("booking") and trusted.get("booking_code"):
        return {
            "type": "fill_ref", "ref": booking["ref"], "name": booking.get("name", ""),
            "role": "textbox", "region": booking.get("region", ""),
            "value": str(trusted["booking_code"]), "field": "booking", "reason": "điền mã phiếu hẹn",
        }
    if memory.get("_m0_submitted"):
        return None
    form_region = member.get("region", "")
    submits = [
        b for b in buttons
        if b.get("region") == form_region and not str(b.get("name") or "").casefold().startswith("cất lại")
    ]
    if len(submits) == 1:
        if isinstance(memory, dict):
            memory["_m0_submitted"] = True
        b = submits[0]
        return {
            "type": "click_ref", "ref": b["ref"], "name": b.get("name", ""),
            "role": "button", "region": b.get("region", ""), "reason": "gửi biểu mẫu đăng nhập",
        }
    return None


def _match_m2_rule_dynamic(dossier: str, rules: str, pkg_options: list[str]) -> tuple[str, str] | None:
    """Khớp quy chế ngưỡng số đơn giản không ngoại lệ (không viết cứng mốc năm); lệch mẫu trả None."""
    if not dossier or not rules or not pkg_options:
        return None
    low_rules = rules.casefold()
    if any(w in low_rules for w in ("ngoại trừ", "trừ khi", "nhưng nếu", "tuy nhiên", "đặc biệt")):
        return None
    ym = re.search(r"năm\s+xuất\s+bản\s*:?\s*(\d{4})\b", dossier, re.IGNORECASE)
    if not ym:
        return None
    year = int(ym.group(1))
    lines = [ln.strip() for ln in rules.splitlines() if ln.strip()]
    lt_line = next((ln for ln in lines if re.search(r"trước\s+năm\s+(\d{4})", ln, re.IGNORECASE)), None)
    ge_line = next((ln for ln in lines if re.search(r"từ\s+năm\s+(\d{4})\s+trở\s+đi", ln, re.IGNORECASE)), None)
    if not lt_line or not ge_line:
        return None
    lt_thr = int(re.search(r"trước\s+năm\s+(\d{4})", lt_line, re.IGNORECASE).group(1))  # type: ignore[union-attr]
    ge_thr = int(re.search(r"từ\s+năm\s+(\d{4})\s+trở\s+đi", ge_line, re.IGNORECASE).group(1))  # type: ignore[union-attr]
    if lt_thr != ge_thr:
        return None
    target_line = lt_line if year < lt_thr else ge_line
    hits = [opt for opt in pkg_options if opt.casefold() in target_line.casefold()]
    if len(hits) == 1:
        return hits[0], target_line
    return None


def _chamber_action(
    snapshot: Snapshot,
    ctx: StepContext,
    llm_tools: Mapping[str, Callable[..., Any]] | None = None,
) -> dict[str, Any] | None:
    if snapshot.get("alerts") or int(ctx.get("consecutive_failures") or 0) > 0:
        return None
    buttons = _visible_refs(snapshot, "button")
    combos = _visible_refs(snapshot, "combobox")
    memory = ctx.get("memory") or {}
    if memory.get("_m2_force_llm"):
        return None
    close = _click_unique(buttons, r"^cất lại:", "đóng cận cảnh đã đọc")
    in_dossier = any(re.search(r"^cất lại:.*hồ sơ", str(b.get("name") or ""), re.IGNORECASE) for b in buttons)
    in_rules = any(re.search(r"^cất lại:.*quy chế", str(b.get("name") or ""), re.IGNORECASE) for b in buttons)
    if not memory.get("_m2_dossier_seen"):
        if close:
            return close if in_rules else None
        return _click_unique(buttons, r"hồ sơ", "mở hồ sơ ấn bản")
    if in_dossier:
        return close
    if not memory.get("_m2_rules_seen"):
        if close:
            return None
        return _click_unique(buttons, r"quy chế", "mở bảng quy chế bảo quản")
    if in_rules:
        return close
    if not combos:
        if close:
            return None
        return _click_unique(buttons, r"trạm điều khiển", "mở trạm điều khiển tủ kính")
    form_vals = ctx.get("form_values") or {}
    dossier = str(memory.get("_m2_dossier_text") or "")
    rules = str(memory.get("_m2_rules_text") or "")

    # Bước chọn bao gói: Tầng 1 khớp quy chế ngưỡng động ($0) -> Tầng 2 call_decision ($0.0001) -> Tầng 3 LLM
    if not form_vals.get("package"):
        pkg_sel = next((c for c in combos if re.search(r"bao gói|phương thức", str(c.get("name") or ""), re.IGNORECASE)), None)
        if pkg_sel is None and len(combos) == 1:
            pkg_sel = combos[0]
        if pkg_sel:
            opts = [str(o) for o in (pkg_sel.get("options") or []) if o and not str(o).strip().startswith("—")]
            chosen_pkg = ""
            rule_line = ""
            dyn = _match_m2_rule_dynamic(dossier, rules, opts)
            if dyn is not None:
                chosen_pkg, rule_line = dyn
            elif llm_tools and "call_decision" in llm_tools and dossier and rules and opts:
                choices = {f"OPT_{i}": opt for i, opt in enumerate(opts, start=1)}
                dec = llm_tools["call_decision"](
                    prompt_text=f"Hồ sơ ấn bản:\n{dossier}\n\nBảng quy chế:\n{rules}",
                    choices=choices,
                    instructions="Đối chiếu Hồ sơ ấn bản với Bảng quy chế của phiên này và chọn đúng 1 phương thức bao gói hợp lệ (tránh phương án bị cấm).",
                )
                pick_key = str((dec or {}).get("choice") or "").strip()
                if pick_key in choices:
                    chosen_pkg = choices[pick_key]
                    rule_line = next((ln for ln in rules.splitlines() if chosen_pkg.casefold() in ln.casefold()), "")
            if chosen_pkg:
                if isinstance(memory, dict) and rule_line:
                    memory["_m2_planned_cabinet"] = rule_line
                return {
                    "type": "select_ref", "ref": pkg_sel["ref"], "name": pkg_sel.get("name", ""),
                    "role": "combobox", "region": pkg_sel.get("region", ""),
                    "value": chosen_pkg, "field": "package", "reason": "chọn bao gói theo quy chế phiên hiện tại",
                }
        return None

    # Bước chọn ngăn tủ: khớp trực tiếp trên dòng quy chế đã chọn ($0) -> call_decision ($0.0001) -> LLM
    if form_vals.get("package") and not form_vals.get("cabinet"):
        planned = str(memory.get("_m2_planned_cabinet") or "").casefold()
        cab_sel = next((c for c in combos if re.search(r"ngăn tủ|tủ khí áp|ngăn", str(c.get("name") or ""), re.IGNORECASE)), None)
        if cab_sel is None and len(combos) >= 2:
            cab_sel = combos[-1]
        if cab_sel:
            opts = [str(o) for o in (cab_sel.get("options") or []) if o and not str(o).strip().startswith("—")]
            hits = [o for o in opts if planned and o.casefold() in planned]
            chosen_cab = hits[0] if len(hits) == 1 else ""
            if not chosen_cab and llm_tools and "call_decision" in llm_tools and dossier and rules and opts:
                choices = {f"CAB_{i}": opt for i, opt in enumerate(opts, start=1)}
                dec = llm_tools["call_decision"](
                    prompt_text=f"Hồ sơ ấn bản:\n{dossier}\n\nBảng quy chế:\n{rules}\n\nBao gói đã chọn: {form_vals.get('package')}",
                    choices=choices,
                    instructions="Chọn đúng 1 ngăn tủ khí áp tương ứng với Hồ sơ và Bảng quy chế.",
                )
                pick_key = str((dec or {}).get("choice") or "").strip()
                if pick_key in choices:
                    chosen_cab = choices[pick_key]
            if chosen_cab:
                return {
                    "type": "select_ref", "ref": cab_sel["ref"], "name": cab_sel.get("name", ""),
                    "role": "combobox", "region": cab_sel.get("region", ""),
                    "value": chosen_cab, "field": "cabinet", "reason": "chọn ngăn tủ khớp quy chế đã đối chiếu",
                }
        return None
    if form_vals.get("package") and form_vals.get("cabinet") and not memory.get("_m2_confirmed"):
        activate_btns = [
            b for b in buttons
            if b.get("region") not in ("", "Căn phòng")
            and not str(b.get("name") or "").casefold().startswith("cất lại")
            and not any(w in str(b.get("region") or "").casefold() for w in ("hủy", "huỷ", "đổi ấn bản", "trả về"))
        ]
        if len(activate_btns) == 1:
            if isinstance(memory, dict):
                memory["_m2_confirmed"] = True
            b = activate_btns[0]
            return {
                "type": "click_ref", "ref": b["ref"], "name": b.get("name", ""),
                "role": "button", "region": b.get("region", ""), "reason": "xác nhận mở khóa tủ khí áp",
            }
    return None


def _cashier_action(snapshot: Snapshot, ctx: StepContext) -> dict[str, Any] | None:
    if int(ctx.get("consecutive_failures") or 0) > 0:
        return None
    buttons = _visible_refs(snapshot, "button")
    dialog_btns = [b for b in buttons if b.get("in_dialog")]
    if len(dialog_btns) == 1:
        b = dialog_btns[0]
        return {
            "type": "click_ref", "ref": b["ref"], "name": b.get("name", ""),
            "role": "button", "region": b.get("region", ""), "reason": "đóng hộp thoại thông báo",
        }
    memory = ctx.get("memory") or {}
    close = _click_unique(buttons, r"^cất lại:", "đóng cận cảnh đã đọc")
    recv = fact_value(memory, "receiver")
    amt = fact_value(memory, "amount")
    stamp = fact_value(memory, "artifact_stamp")
    if not recv or not amt:
        if close:
            return None
        return _click_unique(buttons, r"khay ví", "mở khay ví đọc tài khoản và mức cọc")
    if any(re.search(r"^cất lại:.*khay ví", str(b.get("name") or ""), re.IGNORECASE) for b in buttons):
        return close
    decision = ctx.get("last_submit_decision")
    ledger_checked = bool(ctx.get("ledger_checked"))
    combos = _visible_refs(snapshot, "combobox")
    boxes = _visible_refs(snapshot, "textbox")
    if decision == "PROCEED_TO_OTP" and ledger_checked:
        act = _click_unique(buttons, r"đã có biên lai|nhập otp|sang bước otp|tiếp tục xác thực", "tiếp tục sang bước OTP", field="proceed")
        if act:
            return act
    if decision == "RETRY_SUBMIT_ONCE" and ledger_checked and not combos and not boxes:
        act = _click_unique(buttons, r"thử thanh toán lại|chưa ghi nhận|gửi lại", "gửi lại lệnh cọc theo kết luận Sổ", field="pay")
        if act:
            return act
    if decision == "ABORT_ERROR":
        return None
    if not combos and not boxes:
        if close:
            return None
        return _click_unique(buttons, r"máy thu ngân", "mở máy thu ngân đặt cọc")
    if not stamp:
        return None
    form_vals = ctx.get("form_values") or {}
    stamp_sel = next(
        (c for c in combos if stamp in (c.get("options") or []) or "mã tem" in str(c.get("name") or "").casefold()),
        None,
    )
    if stamp_sel and not form_vals.get("artifact_stamp"):
        return {
            "type": "select_ref", "ref": stamp_sel["ref"], "name": stamp_sel.get("name", ""),
            "role": "combobox", "region": stamp_sel.get("region", ""),
            "value": stamp, "field": "artifact_stamp", "reason": "chọn mã tem đã xác thực",
        }
    recv_box = next(
        (t for t in boxes if any(w in str(t.get("name") or "").casefold() for w in ("tài khoản", "thụ hưởng", "lưu ký", "người nhận"))),
        None,
    )
    if recv_box and not form_vals.get("receiver"):
        return {
            "type": "fill_ref", "ref": recv_box["ref"], "name": recv_box.get("name", ""),
            "role": "textbox", "region": recv_box.get("region", ""),
            "value": recv, "field": "receiver", "reason": "điền tài khoản nhận cọc từ Khay ví",
        }
    amt_box = next(
        (t for t in boxes if any(w in str(t.get("name") or "").casefold() for w in ("số tiền", "mức cọc", "tiền cọc", "khoản cọc"))),
        None,
    )
    if amt_box and not form_vals.get("amount"):
        return {
            "type": "fill_ref", "ref": amt_box["ref"], "name": amt_box.get("name", ""),
            "role": "textbox", "region": amt_box.get("region", ""),
            "value": re.sub(r"\D", "", amt), "field": "amount", "reason": "điền mức cọc từ Khay ví",
        }
    extra_sel = next((c for c in combos if c is not stamp_sel), None)
    if extra_sel and not form_vals.get("wallet_source"):
        opts = [o for o in (extra_sel.get("options") or []) if o and not str(o).strip().startswith("—")]
        if len(opts) == 1:
            return {
                "type": "select_ref", "ref": extra_sel["ref"], "name": extra_sel.get("name", ""),
                "role": "combobox", "region": extra_sel.get("region", ""),
                "value": opts[0], "field": "wallet_source", "reason": "chọn nguồn ví thanh toán",
            }
        return None
    checks = _visible_refs(snapshot, "checkbox")
    unchecked = next((c for c in checks if c.get("checked") is not True), None)
    if unchecked:
        return {
            "type": "check_ref", "ref": unchecked["ref"], "name": unchecked.get("name", ""),
            "role": "checkbox", "region": unchecked.get("region", ""),
            "field": "return_pledge", "reason": "tích cam kết hoàn trả",
        }
    return _click_unique(buttons, r"thanh toán cọc|gửi lệnh cọc|xác nhận đặt cọc", "gửi lệnh đặt cọc đã đối chiếu", field="pay")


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

    if re.fullmatch(r"\d", digit) and re.fullmatch(r"LC-\d{2,}", stamp) and slot:
        if click(r"mở\s+(?:chốt|kh[oó]a)", "mở chốt"):
            log = (memory.get("progress_log") or {}).get("tried_actions_log") or []
            if log and snapshot.get("alerts") and re.search(
                r"mở\s+(?:chốt|kh[oó]a)", str(log[-1].get("name") or ""), re.IGNORECASE
            ):
                # Xóa ứng viên sai và nhường LLM đọc lại manh mối / thử cuốn khác.
                if isinstance(memory, dict):
                    memory.pop("_shelf_candidate", None)
                return None
            return {"type": "set_lock_wheels", "code": digit + stamp[-2:], "reason": "dùng số ngăn kệ và mã trên gáy"}
        return close or click(r"(?:hộp\s+kh(?:óa|oá|oa)|kh(?:óa|oá|oa)\s+đồng|hộp\s+thẻ)", "mở hộp khóa để nhập tổ hợp đã đọc")

    if not memory.get("_shelf_request") and not slot:
        if any(
            re.search(r"^cất lại:\s*(?:tờ dặn|phiếu dặn|giấy nhắn|lời dặn|yêu cầu)", r.get("name", ""), re.IGNORECASE)
            for r in refs
        ):
            return None
        slip_btn = click(r"(?:^tờ dặn|^phiếu dặn|^giấy nhắn|^lời dặn)", "đọc mô tả bìa trước khi dùng thị giác")
        return (close if not slip_btn else slip_btn) if (close or slip_btn) else None
    if not digit:
        return (
            click(r"(?:^kéo ngăn thẻ|kéo ngăn|kéo tay nắm)", "đọc chữ số đầu trên thẻ")
            or close
            or click(r"(?:^ngăn thẻ|^hộc thẻ|^ngăn kéo)", "mở ngăn để đọc chữ số đầu")
        )
    if close:
        return close
    if not visual:
        if any(re.search(r"vị trí\s*\d+$", r.get("name", ""), re.IGNORECASE) for r in refs):
            return None
        return click(r"(?:^đèn\b|giật dây|bật đèn)", "bật đèn để hiện ảnh kệ")
    if slot:
        return click(rf"(?:vị trí\s*{slot}\b|#{slot}\b)", "mở ấn bản mà công cụ thị giác đã chọn")
    query = str(memory.get("_shelf_request") or "").strip()
    if not query:
        return None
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
    context_id = route.get("context_id")
    fast_action: dict[str, Any] | None = None
    if context_id == "tien_sanh":
        fast_action = _lobby_action(snapshot, ctx)
    elif context_id == "muc_luc":
        fast_action = _shelf_action(snapshot, ctx, user_text, bool(route.get("use_visual_decision")))
    elif context_id == "khi_ap":
        fast_action = _chamber_action(snapshot, ctx, llm_tools)
    elif context_id == "thu_ngan":
        fast_action = _cashier_action(snapshot, ctx)
    if fast_action is not None:
        return fast_action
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
    if not isinstance(parsed, Mapping):
        retry_resp = llm_tools["call_chat"](
            system_prompt=sys_p,
            user_text=user_text + "\n\nChỉ trả về đúng 1 JSON hành động hợp lệ theo giao thức.",
            model=str(route.get("model") or ""),
            reasoning_effort=str(route.get("reasoning_effort") or "default"),
            max_output_tokens=route.get("max_output_tokens"),
            temperature=0.0,
            send_image=send_img,
        )
        parsed = retry_resp.get("parsed") if isinstance(retry_resp, Mapping) else None
    if isinstance(parsed, Mapping):
        if context_id == "khi_ap" and parsed.get("type") == "select_ref":
            mem = ctx.get("memory")
            if isinstance(mem, dict) and parsed.get("reason"):
                mem["_m2_planned_cabinet"] = str(parsed.get("reason"))
        return dict(parsed)
    return None
