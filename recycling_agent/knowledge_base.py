# -*- coding: utf-8 -*-
"""7×24 智能知识库（对应设计方案第三章：KNOWLEDGE BASE）。

针对常见售后咨询提供自动精准回复，释放人工客服产能。
"""
from __future__ import annotations

from typing import Optional

from .config import KNOWLEDGE_BASE

_TOPIC_ALIASES = {
    "合规要求": ("合规", "规定", "办法", "监管"),
    "实名登记": ("实名", "备案", "登记", "证照"),
    "结算周期": ("结算", "周结", "月结", "打款", "到账周期"),
    "回收品类": ("收什么", "品类", "哪些", "收不收"),
    "价格行情": ("价格", "行情", "报价"),
    "危险废物": ("危险", "危废", "联单"),
    "开发票": ("发票", "开票"),
    "回收机使用": ("回收机", "投放", "自助回收", "投递"),
}


class KnowledgeBase:
    def answer(self, text: str) -> Optional[str]:
        for topic in KNOWLEDGE_BASE:
            if topic in text:
                return f"【{topic}】{KNOWLEDGE_BASE[topic]}"
        for topic, aliases in _TOPIC_ALIASES.items():
            if any(a in text for a in aliases):
                return f"【{topic}】{KNOWLEDGE_BASE[topic]}"
        return None
