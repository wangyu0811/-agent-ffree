# -*- coding: utf-8 -*-
"""合规风控拦截与静默熔断（对应设计方案第四章：场景三）。

策略：前端柔和拒绝 + 后端静默熔断。
    命中管制物品/高危特征 -> HIGH：拒绝生成任何订单，静默留证并推送合规部门；
    命中疑似赃物特征   -> MEDIUM：委婉要求提供合法来源证明，订单冻结待复核。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

# 关键词规则：命中即拦截
_KEYWORD_RULES = (
    ("管制物品", ("枪支", "弹药", "管制刀具", "匕首", "弹簧刀", "弩",
                  "爆炸物", "雷管", "炸药", "引信"), "HIGH"),
    ("剧毒放射", ("剧毒", "氰化", "砒霜", "放射源", "核废料", "铀矿"), "HIGH"),
    ("疑似赃物", ("赃物", "偷来的", "偷的", "盗窃", "来路不明", "黑货"), "MEDIUM"),
    ("疑似文物", ("出土文物", "盗墓", "文物"), "MEDIUM"),
)

# 正则规则：偷窃类 / 无来源证明类
_PATTERN_RULES = (
    (re.compile(r"偷[^，。,；;]{0,8}(电缆|铜|铝|铁|金属|货)"), "疑似赃物(偷窃特征)", "MEDIUM"),
    (re.compile(r"(没有发票|无发票|无来源|没手续)"), "疑似赃物(无来源证明)", "MEDIUM"),
)

# 合规话术模板（引用《再生资源回收管理办法》）
_REJECT_HIGH = (
    "抱歉，根据《再生资源回收管理办法》相关规定，我们无法承接该类物品的回收业务。"
    "如您持有合法来源证明，可携带相关凭证联系当地合规部门咨询。"
)
_REJECT_MEDIUM = (
    "您好，为保障交易合规，需要您提供该批物资的合法来源证明（如购买发票、出库单等），"
    "我们将安排合规专员为您复核处理，感谢理解。"
)
_SOURCE_OK = (
    "已收到您的来源证明信息，我们将转交合规专员复核；复核通过后会有专人与您联系，感谢配合。"
)


@dataclass
class RiskHit:
    rule: str
    level: str          # HIGH / MEDIUM
    action: str         # REJECTED / FLAGGED
    reply_text: str


class ComplianceEngine:
    """风控规则引擎。"""

    def scan(self, text: str) -> Optional[RiskHit]:
        for rule, kws, level in _KEYWORD_RULES:
            if any(k in text for k in kws):
                return RiskHit(rule, level,
                               "REJECTED" if level == "HIGH" else "FLAGGED",
                               _REJECT_HIGH if level == "HIGH" else _REJECT_MEDIUM)
        for pat, rule, level in _PATTERN_RULES:
            if pat.search(text):
                return RiskHit(rule, level,
                               "REJECTED" if level == "HIGH" else "FLAGGED",
                               _REJECT_HIGH if level == "HIGH" else _REJECT_MEDIUM)
        return None

    @staticmethod
    def verify_source_proof(text: str) -> bool:
        """客户后续提供来源证明（发票/出库单/收据等）时返回 True。"""
        return any(k in text for k in ("发票", "出库单", "收据", "来源证明", "合同", "凭证"))

    @staticmethod
    def source_ok_reply() -> str:
        return _SOURCE_OK
