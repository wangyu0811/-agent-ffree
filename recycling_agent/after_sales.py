# -*- coding: utf-8 -*-
"""售后闭环引擎（对应设计方案第三章）。

SLA 分级矩阵 -> 工单流转(安抚建档/证据收集/跨部门流转/补偿闭环) ->
超时自动升级预警 -> 满意度归档 -> 数据复盘闭环。
"""
from __future__ import annotations

import time
from collections import Counter
from datetime import datetime
from typing import Callable, List, Optional

from .config import SLA_MATRIX
from .models import Ticket

_LEVEL_CHAIN = ("常规", "紧急", "复杂")


class AfterSalesEngine:
    def __init__(self, storage, wecom, finance,
                 now_fn: Optional[Callable[[], float]] = None):
        self.storage = storage
        self.wecom = wecom
        self.finance = finance
        self._now = now_fn or (lambda: time.time())
        self._seq = 0

    # ---------- 时间 ----------
    def now(self) -> float:
        return self._now()

    def now_str(self) -> str:
        return datetime.fromtimestamp(self.now()).strftime("%Y-%m-%d %H:%M:%S")

    # ---------- 分级 ----------
    @staticmethod
    def classify_level(issue: str) -> str:
        if issue in ("重量争议", "漏收错收"):
            return "紧急"
        if issue in ("合同纠纷", "批量质量不达标"):
            return "复杂"
        return "常规"

    # ---------- 工单生命周期 ----------
    def create_ticket(self, contact_id: str, contact_name: str,
                      order_id: str, issue: str) -> Ticket:
        self._seq += 1
        level = self.classify_level(issue)
        sla = SLA_MATRIX[level]
        now = self.now()
        ticket = Ticket(
            id=f"T{datetime.fromtimestamp(now):%Y%m%d%H%M%S}{self._seq:02d}",
            contact_id=contact_id,
            contact_name=contact_name,
            order_id=order_id,
            issue=issue,
            level=level,
            status="OPEN",
            response_deadline_ts=now + sla["response_hours"] * 3600,
            resolve_deadline_ts=now + sla["deadline_days"] * 86400,
        )
        self.storage.save_ticket(ticket)
        # STEP03 跨部门流转：API 推送至质检/调度主管，启动 SLA 倒计时
        self.wecom.notify(
            sla["escalate_to"],
            f"新售后工单 {ticket.id}（{issue}·{level}级）",
            f"客户：{contact_name}\n响应时限：{sla['response_hours']}h，"
            f"处置时限：{sla['deadline_days']} 个工作日",
        )
        return ticket

    def add_evidence(self, ticket_id: str, evidence_desc: str) -> Optional[Ticket]:
        ticket = self.storage.get_ticket(ticket_id)
        if not ticket:
            return None
        ticket.evidence.append(evidence_desc)
        ticket.status = "INVESTIGATING"
        self.storage.save_ticket(ticket)
        return ticket

    def compensate(self, ticket_id: str, amount: float) -> Optional[Ticket]:
        ticket = self.storage.get_ticket(ticket_id)
        if not ticket:
            return None
        ticket.status = "COMPENSATION"
        ticket.compensation_amount = amount
        ticket.voucher_no = self.finance.create_compensation_voucher(ticket_id, amount)
        self.storage.save_ticket(ticket)
        return ticket

    def close(self, ticket_id: str, satisfaction: int = 0) -> Optional[Ticket]:
        ticket = self.storage.get_ticket(ticket_id)
        if not ticket:
            return None
        ticket.status = "CLOSED"
        ticket.satisfaction = satisfaction
        self.storage.save_ticket(ticket)
        return ticket

    # ---------- SLA 超时自动升级预警 ----------
    def check_sla_escalations(self) -> List[str]:
        notes = []
        for t in self.storage.list_tickets():
            if t.status == "CLOSED" or t.escalated:
                continue
            if self.now() <= t.response_deadline_ts:
                continue
            t.escalated = True
            idx = _LEVEL_CHAIN.index(t.level)
            if idx < len(_LEVEL_CHAIN) - 1:
                t.level = _LEVEL_CHAIN[idx + 1]
            self.storage.save_ticket(t)
            sla = SLA_MATRIX[t.level]
            msg = (f"[SLA 超时升级] 工单 {t.id}（{t.issue}）已超响应时限，"
                   f"升级为{t.level}级，转交 {sla['escalate_to']} 督办")
            self.wecom.notify(sla["escalate_to"], "SLA 超时预警", msg)
            notes.append(msg)
        return notes

    # ---------- 数据复盘闭环 ----------
    def review_report(self) -> str:
        tickets = self.storage.list_tickets()
        if not tickets:
            return "暂无售后数据，尚不足以形成复盘报告。"
        counts = Counter(t.issue for t in tickets)
        top = counts.most_common(3)
        closed = sum(1 for t in tickets if t.status == "CLOSED")
        avg_sat = (
            sum(t.satisfaction for t in tickets if t.satisfaction > 0)
            / max(sum(1 for t in tickets if t.satisfaction > 0), 1)
        )
        lines = [
            f"售后工单复盘（共 {len(tickets)} 单，闭环 {closed} 单，平均满意度 {avg_sat:.1f}/5）",
            "高频问题 TOP3：" + "、".join(f"{name}({n})" for name, n in top),
            "改进建议：" + ("优化计量流程与分拣标准（针对高频问题）" if top else "暂无"),
        ]
        return "\n".join(lines)
