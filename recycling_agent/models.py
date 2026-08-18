# -*- coding: utf-8 -*-
"""数据模型定义（订单 / 联系人 / 车辆 / 工单 / 风控事件）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class WasteCategory:
    """废料品类（含演示用吨单价；危险废物为负值表示按处理费结算）。"""
    code: str
    name: str
    aliases: list
    price_per_ton: float
    hazardous: bool = False

    def describe(self) -> str:
        tag = "【危险废物·按处理费结算】" if self.hazardous else ""
        return f"{self.name}（{self.price_per_ton:,.0f} 元/吨）{tag}".strip()


@dataclass
class Contact:
    user_id: str
    name: str = ""
    phone: str = ""
    credit_rating: str = "A"           # A/B/C，来自 ERP 信用校验
    settlement_mode: str = "月结"       # 周结/月结
    contract_mode: str = "单次"         # 单次/定期/包年
    address: str = ""
    lat: float = 0.0
    lng: float = 0.0
    registered_no: str = ""            # 公安实名备案号

    def display_name(self) -> str:
        return self.name or self.user_id


@dataclass
class OrderDraft:
    """接单状态机产出的结构化订单草稿。"""
    category: Optional[str] = None        # 品类 code
    category_name: Optional[str] = None
    weight_kg: Optional[float] = None
    address: Optional[str] = None
    lat: float = 0.0
    lng: float = 0.0
    pickup_window: Optional[str] = None
    settlement_mode: Optional[str] = None

    def missing_fields(self) -> list:
        miss = []
        if not self.category:
            miss.append("废料品类")
        if self.weight_kg is None:
            miss.append("预估重量")
        if not self.address:
            miss.append("上门地址")
        return miss

    def summary(self) -> str:
        return (
            f"品类: {self.category_name or self.category or '未填'} | "
            f"重量: {('%s kg' % self.weight_kg) if self.weight_kg is not None else '未填'} | "
            f"地址: {self.address or '未填'} | "
            f"上门时间: {self.pickup_window or '未填'}"
        )


@dataclass
class Order:
    id: str
    contact_id: str
    contact_name: str
    category_code: str
    category_name: str
    weight_kg: float
    address: str
    lat: float
    lng: float
    pickup_window: str
    settlement_mode: str
    status: str = "CREATED"              # DRAFT/CREATED/DISPATCHED/PICKED/SETTLED/CANCELLED/REJECTED
    vehicle_plate: str = ""
    eta_minutes: int = 0
    order_no: str = ""
    hazardous: bool = False
    manifest_no: str = ""                # 危险废物转移联单号
    created_at: str = ""

    def __post_init__(self):
        if not self.created_at:
            self.created_at = now_str()


@dataclass
class Vehicle:
    plate: str
    capacity_kg: float
    current_load_kg: float = 0.0
    lat: float = 0.0
    lng: float = 0.0
    available: bool = True

    @property
    def free_capacity(self) -> float:
        return self.capacity_kg - self.current_load_kg


@dataclass
class Ticket:
    """售后工单（SLA 分级）。"""
    id: str
    contact_id: str
    contact_name: str
    order_id: str
    issue: str                           # 重量争议/漏收错收/发票/投诉/合同纠纷...
    level: str                           # 常规/紧急/复杂
    status: str = "OPEN"                 # OPEN/EVIDENCE/INVESTIGATING/COMPENSATION/CLOSED
    response_deadline_ts: float = 0.0    # epoch 秒
    resolve_deadline_ts: float = 0.0
    escalated: bool = False
    evidence: list = field(default_factory=list)
    compensation_amount: float = 0.0
    voucher_no: str = ""
    satisfaction: int = 0                # 1-5
    created_at: str = ""

    def __post_init__(self):
        if not self.created_at:
            self.created_at = now_str()


@dataclass
class RiskEvent:
    """合规风控事件（静默留证）。"""
    id: str
    user_id: str
    text: str
    rule: str
    level: str                           # HIGH / MEDIUM
    action: str                          # REJECTED / FLAGGED
    device_fingerprint: str
    ip: str
    created_at: str = ""

    def __post_init__(self):
        if not self.created_at:
            self.created_at = now_str()


@dataclass
class MachineSession:
    """C 端回收机 IoT 投递会话（扫码-投递-自动称重-收益进账）。"""
    id: str
    machine_id: str
    user_id: str
    items: list = field(default_factory=list)   # [{category,name,weight_kg,earnings}]
    total_weight: float = 0.0
    total_earnings: float = 0.0
    status: str = "SCANNED"              # SCANNED/DEPOSITING/SETTLED
    tx_no: str = ""                      # 收益入账交易号
    receipt_no: str = ""                 # 电子凭证号（防篡改磅单）
    created_at: str = ""

    def __post_init__(self):
        if not self.created_at:
            self.created_at = now_str()
