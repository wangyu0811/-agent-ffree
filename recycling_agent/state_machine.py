# -*- coding: utf-8 -*-
"""业务接单对话状态机（对应设计方案第四章：场景一）。

四步状态机：意图触发 -> 要素补全 -> 系统调用 -> 双向通知
    IDLE --意图触发--> COLLECTING --要素补全--> REVIEWING
    REVIEWING --客户确认--> (交由 Agent 执行系统调用) --> NOTIFIED
"""
from __future__ import annotations

from typing import Optional, Tuple

from .models import Contact, OrderDraft
from .nlu import NLUResult

CONFIRM_WORDS = ("确认", "下单", "可以", "好的", "没问题", "ok", "OK",
                 "行", "是", "对", "就这样", "没问题了")

_REQUIRED_HINTS = {
    "废料品类": "请告知废料品类（如废铜、废铝、废钢、废纸等）",
    "预估重量": "请告知预估重量（如 3 吨 / 500 公斤）",
    "上门地址": "请提供上门地址（含路名/门牌号更佳）",
}


def apply_entities(draft: OrderDraft, nlu: NLUResult) -> None:
    if nlu.category:
        draft.category = nlu.category
        draft.category_name = nlu.category_name
    if nlu.weight_kg is not None:
        draft.weight_kg = nlu.weight_kg
    if nlu.address:
        draft.address = nlu.address
        draft.lat, draft.lng = nlu.lat, nlu.lng
    if nlu.pickup_window:
        draft.pickup_window = nlu.pickup_window
    if nlu.settlement_mode:
        draft.settlement_mode = nlu.settlement_mode


class OrderDialog:
    STATE_IDLE = "IDLE"
    STATE_COLLECTING = "COLLECTING"
    STATE_REVIEWING = "REVIEWING"
    STATE_NOTIFIED = "NOTIFIED"

    def __init__(self, contact: Contact):
        self.contact = contact
        self.state = self.STATE_IDLE
        self.draft = OrderDraft()

    def reset(self) -> None:
        self.state = self.STATE_IDLE
        self.draft = OrderDraft()

    def handle(self, text: str, nlu: NLUResult) -> Tuple[str, Optional[OrderDraft]]:
        """返回 (回复文本, 确认后的草稿或 None)。"""
        if self.state in (self.STATE_IDLE, self.STATE_NOTIFIED):
            # 意图触发：开始新一轮要素补全
            self.reset()
            self.state = self.STATE_COLLECTING
            apply_entities(self.draft, nlu)
            missing = self.draft.missing_fields()
            if not missing:
                self.state = self.STATE_REVIEWING
                return (f"已为您生成订单草稿：{self.draft.summary()}。"
                        f"回复“确认”即可下单。", None)
            asks = "；".join(_REQUIRED_HINTS[m] for m in missing)
            return f"收到，正在为您生成订单草稿。{asks}", None

        if self.state == self.STATE_COLLECTING:
            apply_entities(self.draft, nlu)
            missing = self.draft.missing_fields()
            if missing:
                asks = "；".join(_REQUIRED_HINTS[m] for m in missing)
                return f"还差一点信息：{asks}", None
            self.state = self.STATE_REVIEWING
            return (f"订单草稿已齐备：{self.draft.summary()}。"
                    f"回复“确认”即可下单，也可继续补充。", None)

        # REVIEWING
        if any(c in text for c in CONFIRM_WORDS):
            self.state = self.STATE_NOTIFIED
            return "确认下单。", self.draft
        apply_entities(self.draft, nlu)
        missing = self.draft.missing_fields()
        if missing:
            self.state = self.STATE_COLLECTING
            asks = "；".join(_REQUIRED_HINTS[m] for m in missing)
            return f"好的，还需要：{asks}", None
        return (f"草稿已更新：{self.draft.summary()}。"
                f"回复“确认”下单。", None)
