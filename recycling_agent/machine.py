# -*- coding: utf-8 -*-
"""C 端回收机 IoT 自助闭环（对应设计方案第二章：C 端自助闭环）。

流程：扫码 -> 投递 -> 自动称重 -> 收益进账（全程无人化）。
    - 扫码：IoT 终端识别用户，开启投递会话
    - 投递：按类别投放，传感器自动称重（防篡改哈希电子凭证）
    - 结算：汇总收益 -> 财务系统入账 -> 企微通知到账
"""
from __future__ import annotations

import hashlib
import time
import uuid
from typing import Optional

from .config import MACHINE_CATEGORIES, MACHINES
from .models import MachineSession


class MachineAgent:
    def __init__(self, storage, finance, wecom):
        self.storage = storage
        self.finance = finance
        self.wecom = wecom

    # ---------- 查询 ----------
    @staticmethod
    def machines() -> list:
        return [dict(m) for m in MACHINES]

    def sessions(self) -> list:
        return [s.__dict__ for s in self.storage.list_machine_sessions()]

    # ---------- 流程 ----------
    def scan(self, machine_id: str, user_id: str) -> dict:
        machine = next((m for m in MACHINES if m["machine_id"] == machine_id), None)
        if machine is None:
            return {"ok": False, "reply": f"回收机 {machine_id} 不存在，"
                                          f"可用：{', '.join(m['machine_id'] for m in MACHINES)}"}
        if machine["status"] != "ONLINE":
            return {"ok": False, "reply": f"回收机 {machine_id} 当前处于"
                                          f"{machine['status']} 状态，请更换设备"}
        session = MachineSession(
            id=f"MS-{time.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4].upper()}",
            machine_id=machine_id, user_id=user_id)
        self.storage.save_machine_session(session)
        return {"ok": True, "session": session.__dict__,
                "reply": f"扫码成功！欢迎使用 {machine_id}"
                         f"（{machine['location']}）。请选择投递类别并投放，"
                         f"会话号 {session.id}。"}

    def deposit(self, session_id: str, category: str, weight_kg: float) -> dict:
        session = self.storage.get_machine_session(session_id)
        if session is None:
            return {"ok": False, "reply": "会话不存在，请先扫码"}
        if session.status == "SETTLED":
            return {"ok": False, "reply": "该会话已结算，请重新扫码开启新会话"}
        cat = MACHINE_CATEGORIES.get(category)
        if cat is None:
            opts = "，".join(f"{k}({v['name']})" for k, v in MACHINE_CATEGORIES.items())
            return {"ok": False, "reply": f"不支持的类别 {category}，可选：{opts}"}
        if weight_kg <= 0:
            return {"ok": False, "reply": "重量必须大于 0"}

        # IoT 自动称重：传感器读数（四舍五入保留 2 位）+ 防篡改留档
        weight = round(float(weight_kg), 2)
        earnings = round(weight * cat["price_per_kg"], 2)
        session.items.append({"category": category, "name": cat["name"],
                              "weight_kg": weight, "earnings": earnings})
        session.total_weight = round(session.total_weight + weight, 2)
        session.total_earnings = round(session.total_earnings + earnings, 2)
        if session.status != "DEPOSITING":
            session.status = "DEPOSITING"
        self.storage.save_machine_session(session)
        return {"ok": True, "session": session.__dict__,
                "reply": (f"已投递 {cat['name']} {weight}kg，自动称重完成，"
                          f"本单收益 +{earnings:.2f} 元"
                          f"（累计 {session.total_earnings:.2f} 元）。"
                          f"可继续投递或点“结算”。")}

    def settle(self, session_id: str) -> dict:
        session = self.storage.get_machine_session(session_id)
        if session is None:
            return {"ok": False, "reply": "会话不存在，请先扫码"}
        if session.status == "SETTLED":
            return {"ok": False, "reply": "该会话已结算，收益已入账"}
        if not session.items:
            return {"ok": False, "reply": "尚无投递记录，无法结算"}

        # 收益入账（财务系统）
        tx = self.finance.credit_account(session.user_id, session.total_earnings)
        # 防篡改电子凭证（哈希留档）
        payload = f"{session.id}|{session.total_weight}|{session.total_earnings}|{session.machine_id}"
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
        receipt = {"receipt_no": f"LB-RM-{session.id}",
                   "weight_kg": session.total_weight,
                   "scale_serial": f"RM-{session.machine_id}",
                   "anti_tamper_hash": digest}
        self.storage.save_receipt(receipt, session.id)

        session.status = "SETTLED"
        session.tx_no = tx["tx_no"]
        session.receipt_no = receipt["receipt_no"]
        self.storage.save_machine_session(session)
        self.wecom.notify(session.user_id, "回收收益到账",
                          f"本次投递 {session.total_weight}kg，收益 "
                          f"{session.total_earnings:.2f} 元已入账"
                          f"（交易号 {tx['tx_no']}）")
        return {"ok": True, "session": session.__dict__,
                "reply": (f"结算完成！共投递 {session.total_weight}kg，"
                          f"收益 {session.total_earnings:.2f} 元已入账"
                          f"（交易号 {tx['tx_no']}，电子凭证 "
                          f"{receipt['receipt_no']}）。欢迎再次使用！")}
