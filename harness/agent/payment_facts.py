"""Đọc dữ kiện thanh toán còn hiệu lực từ bộ nhớ ba ngăn."""

import re
from typing import Any, Mapping

FACT_KEYS = {
    "artifact_stamp": ("selected_stamp", "artifact_stamp", "stamp"),
    "receiver": ("wallet_receiver", "receiver", "receiver_account"),
    "amount": ("deposit_amount", "wallet_amount", "amount"),
}
PATTERNS = {
    "artifact_stamp": r"LC-\d+",
    "receiver": r"TK-[A-Z0-9-]+",
    "amount": r"\d[\d.,_ ]*(?:đ|vnd)?",
}

def fact_value(memory: Mapping[str, Any], field: str) -> str:
    facts = memory.get("verified_facts") or {}
    if isinstance(facts, Mapping):
        entries = [(key, facts[key]) for key in FACT_KEYS[field] if key in facts]
        entries.extend(reversed(list(facts.items())))
    else:
        entries = [("", fact) for fact in reversed(facts)]
    for key, fact in entries:
        if not isinstance(fact, Mapping) or fact.get("status") not in ("verified_active", "verified"):
            continue
        value = str(fact.get("value") or "").strip()
        if re.fullmatch(PATTERNS[field], value, re.IGNORECASE):
            if field != "amount" or (fact.get("key", key) in FACT_KEYS[field]
                                      or "cọc" in str((fact.get("evidence") or {}).get("exact_text", "")).casefold()):
                return value
    return ""
