# -*- coding: utf-8 -*-
"""模拟外部系统 API 对接客户端（对应设计方案第五章：核心系统 API 对接清单）。

    ERP(P0)  客户信用校验 / 订单创建 / 结算规则
    WMS(P0)  库位容量 / 车辆锁定 / 防篡改电子磅单
    财务(P1) 对账单 / 电子发票 / 补差价凭证
    监管(P0) 生产性废旧金属实名登记上报 / 危险废物转移联单
    企业微信  内部跨部门通知 / 司机端任务下发

真实环境中各方法体替换为 HTTP/gRPC 调用即可，接口签名保持不变。
"""
from __future__ import annotations

import hashlib
import time
import uuid


def _no(prefix: str) -> str:
    return f"{prefix}-{time.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"


class ErpClient:
    """内部 ERP 系统：客户与订单中心。"""

    def __init__(self, latency: float = 0.0):
        self.latency = latency

    def check_credit(self, contact) -> dict:
        self._sleep()
        rating = getattr(contact, "credit_rating", "A") or "A"
        return {"rating": rating, "passed": rating != "C",
                "note": "信用校验通过" if rating != "C" else "信用评级 C，需人工复核"}

    def create_order(self, draft) -> dict:
        self._sleep()
        return {"order_no": _no("SO"), "status": "CREATED"}

    def get_settlement_rule(self, contact) -> str:
        self._sleep()
        return getattr(contact, "settlement_mode", "月结") or "月结"

    def _sleep(self):
        if self.latency:
            time.sleep(self.latency)


class WmsClient:
    """内部 WMS 系统：仓储与调度中心。"""

    def __init__(self, latency: float = 0.0):
        self.latency = latency

    def query_capacity(self, warehouse: str = "主仓") -> dict:
        self._sleep()
        return {"warehouse": warehouse, "available_slots": 120, "note": "库位充足"}

    def lock_vehicle(self, plate: str) -> dict:
        self._sleep()
        return {"locked": True, "plate": plate, "reservation_no": _no("RS")}

    def record_weighing(self, order_id: str, weight_kg: float,
                        scale_id: str = "SC-001") -> dict:
        """现场过磅 -> 生成防篡改电子磅单（IoT 直连 + 哈希防篡改）。"""
        self._sleep()
        payload = f"{order_id}|{weight_kg}|{scale_id}|{time.time()}"
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
        return {"receipt_no": _no("LB"), "weight_kg": weight_kg,
                "scale_serial": scale_id, "anti_tamper_hash": digest,
                "verified": True}

    def _sleep(self):
        if self.latency:
            time.sleep(self.latency)


class FinanceClient:
    """财务结算系统：对账与发票中心。"""

    def __init__(self, latency: float = 0.0):
        self.latency = latency

    def trigger_statement(self, contact_id: str, period: str) -> dict:
        self._sleep()
        return {"statement_no": _no("ST"), "period": period, "status": "GENERATED"}

    def request_invoice(self, order_no: str, amount: float) -> dict:
        self._sleep()
        return {"invoice_no": _no("INV"), "order_no": order_no,
                "amount": amount, "type": "增值税专用发票"}

    def create_compensation_voucher(self, ticket_id: str, amount: float) -> str:
        self._sleep()
        return _no("VC")

    def credit_account(self, user_id: str, amount: float) -> dict:
        """C 端回收机收益入账。"""
        self._sleep()
        return {"tx_no": _no("TX"), "user_id": user_id,
                "amount": round(amount, 2), "status": "CREDITED"}

    def _sleep(self):
        if self.latency:
            time.sleep(self.latency)


class RegulatorClient:
    """外部监管平台：公安备案 / 环保监管。"""

    def __init__(self, latency: float = 0.0):
        self.latency = latency

    def report_real_name(self, contact) -> dict:
        """生产性废旧金属实名登记自动上报。"""
        self._sleep()
        return {"registered_no": _no("BA"), "status": "REPORTED"}

    def generate_transfer_manifest(self, waste_name: str, weight_kg: float,
                                   plate: str) -> dict:
        """危险废物转移联单（五联单）自动生成。"""
        self._sleep()
        return {"manifest_no": _no("HW"), "waste": waste_name,
                "weight_kg": weight_kg, "plate": plate, "copies": 5}

    def _sleep(self):
        if self.latency:
            time.sleep(self.latency)


class WecomClient:
    """企业微信内部通知（跨部门流转 / 司机端任务下发）。"""

    def __init__(self, latency: float = 0.0):
        self.latency = latency

    def notify(self, receiver: str, title: str, body: str = "") -> dict:
        self._sleep()
        return {"msg_id": _no("WX"), "receiver": receiver, "title": title}

    def _sleep(self):
        if self.latency:
            time.sleep(self.latency)
