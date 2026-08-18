# -*- coding: utf-8 -*-
"""资源回收 Agent 编排层。

处理管线（对应设计方案各章）：
    合规风控扫描 -> NLU 意图识别 -> 业务路由
    （接单状态机 / 行情报价 / 售后工单 / 知识库）
    -> 系统调用（ERP/WMS/派单/财务/监管/企微）-> 双向通知 -> SQLite 落库
"""
from __future__ import annotations

import hashlib
import time
import uuid
from typing import Optional

from .after_sales import AfterSalesEngine
from .api_clients import (ErpClient, FinanceClient, RegulatorClient,
                          WecomClient, WmsClient)
from .compliance import ComplianceEngine
from .config import CATEGORY_BY_CODE, DEFAULT_PICKUP, SLA_MATRIX, VEHICLES
from .dispatch import plan_dispatch
from .knowledge_base import KnowledgeBase
from .llm import LLMIntentionEngine
from .machine import MachineAgent
from .models import Contact, Order, OrderDraft, RiskEvent
from .nlu import (INTENT_AFTER_SALES, INTENT_FALLBACK, INTENT_GREETING,
                  INTENT_KNOWLEDGE, INTENT_ORDER_CREATE, INTENT_ORDER_INQUIRY,
                  NLUResult, parse)
from .state_machine import OrderDialog
from .storage import Storage

_EVIDENCE_HINTS = ("有视频", "视频", "有照片", "照片", "有监控", "监控",
                   "有单据", "单据", "证据", "截图", "拍了")


def make_fingerprint(user_id: str) -> str:
    return hashlib.sha256(f"fp-{user_id}".encode("utf-8")).hexdigest()[:16]


class ResourceAgent:
    def __init__(self, db_path=None, latency: float = 0.0):
        self.storage = Storage(db_path)
        self.compliance = ComplianceEngine()
        self.kb = KnowledgeBase()
        self.erp = ErpClient(latency)
        self.wms = WmsClient(latency)
        self.finance = FinanceClient(latency)
        self.regulator = RegulatorClient(latency)
        self.wecom = WecomClient(latency)
        self.after_sales = AfterSalesEngine(self.storage, self.wecom, self.finance)
        self.llm = LLMIntentionEngine()
        self.machine = MachineAgent(self.storage, self.finance, self.wecom)
        self.dialogs: dict = {}
        self._order_seq = 0

    # ---------- 基础 ----------
    def get_contact(self, user_id: str, name: str = "") -> Contact:
        c = self.storage.get_contact(user_id)
        if c is None:
            c = Contact(user_id=user_id, name=name or f"客户{user_id[-6:]}")
            self.storage.upsert_contact(c)
        return c

    def _next_order_id(self) -> str:
        self._order_seq += 1
        return f"ORD-{int(time.time())}-{self._order_seq:02d}"

    # ---------- 消息处理主入口 ----------
    def handle_message(self, user_id: str, text: str, channel: str = "cli",
                       device_fingerprint: Optional[str] = None,
                       ip: str = "127.0.0.1") -> dict:
        text = (text or "").strip()
        contact = self.get_contact(user_id)
        result = {"user_id": user_id, "channel": channel, "intent": None,
                  "intent_name": None, "replies": [], "actions": [],
                  "risk": None, "data": {}}

        # 1) 合规风控：前端柔和拒绝 + 后端静默熔断
        risk = self.compliance.scan(text)
        if risk:
            fp = device_fingerprint or make_fingerprint(user_id)
            self.storage.save_risk_event(RiskEvent(
                id=uuid.uuid4().hex[:12].upper(), user_id=user_id, text=text,
                rule=risk.rule, level=risk.level, action=risk.action,
                device_fingerprint=fp, ip=ip))
            result["risk"] = risk.level
            result["intent_name"] = "合规拦截"
            result["actions"].append({"type": "risk_blocked", "rule": risk.rule,
                                      "level": risk.level})
            result["replies"].append(risk.reply_text)
            if risk.level == "HIGH":
                self.wecom.notify("合规部门", f"[高风险拦截] {risk.rule}",
                                  f"用户 {user_id} 触发规则 {risk.rule}，"
                                  f"已静默留证（指纹 {fp}）并冻结订单能力")
                result["actions"].append({"type": "wecom_notify", "to": "合规部门"})
            else:
                result["replies"].append(
                    "（该请求已被系统记录，待合规专员复核）")
            return result

        # 2) NLU 意图识别（优先 LLM，未配置/失败自动回退规则引擎）
        nlu = parse(text, self.llm if self.llm.available else None)
        result["intent"] = nlu.intent
        result["intent_name"] = nlu.intent_name
        result["nlu_engine"] = "llm" if self.llm.available else "rule"

        # 3) 业务路由
        active_dialog = self.dialogs.get(user_id)
        dialog_active = (active_dialog is not None
                         and active_dialog.state in (active_dialog.STATE_COLLECTING,
                                                     active_dialog.STATE_REVIEWING))
        open_tickets = [t for t in self.storage.list_tickets()
                        if t.contact_id == user_id and t.status != "CLOSED"]

        if nlu.intent == INTENT_ORDER_CREATE or dialog_active:
            self._route_order(contact, text, nlu, result)
        elif nlu.intent == INTENT_AFTER_SALES or (open_tickets and nlu.intent == INTENT_FALLBACK):
            self._route_after_sales(contact, text, nlu, result)
        elif nlu.intent == INTENT_ORDER_INQUIRY:
            result["replies"].append(self._price_quote(nlu))
        elif nlu.intent == INTENT_KNOWLEDGE:
            ans = self.kb.answer(text) or (
                "您可以咨询：回收品类、价格行情、结算周期、实名登记、"
                "合规要求、危险废物处置、开发票等。")
            result["replies"].append(ans)
        elif nlu.intent == INTENT_GREETING or "帮助" in text:
            result["replies"].append(self._greeting())
        else:
            result["replies"].append(
                "抱歉，我暂时无法理解您的需求。可以帮您：下单回收、查询行情、"
                "咨询售后、了解合作与合规要求。输入“帮助”查看功能。")

        # 4) SLA 巡检（每次消息触发，防止超时工单滞留）
        for note in self.after_sales.check_sla_escalations():
            result["actions"].append({"type": "sla_escalation", "note": note})
        return result

    # ---------- 接单 ----------
    def _route_order(self, contact: Contact, text: str, nlu: NLUResult,
                     result: dict) -> None:
        dialog = self.dialogs.get(contact.user_id)
        if dialog is None:
            dialog = OrderDialog(contact)
            self.dialogs[contact.user_id] = dialog
        reply, draft = dialog.handle(text, nlu)
        result["replies"].append(reply)
        result["data"]["dialog_state"] = dialog.state
        if draft is not None:
            order = self._create_order(contact, draft, result)
            result["data"]["order"] = order.id

    def _create_order(self, contact: Contact, draft: OrderDraft,
                      result: dict) -> Order:
        order_id = self._next_order_id()
        hazardous = bool(draft.category and
                         CATEGORY_BY_CODE.get(draft.category, None) and
                         CATEGORY_BY_CODE[draft.category].hazardous)

        # ① ERP 信用校验
        credit = self.erp.check_credit(contact)
        result["actions"].append({"type": "erp_check_credit", **credit})
        if not credit["passed"]:
            order = Order(id=order_id, contact_id=contact.user_id,
                          contact_name=contact.display_name(),
                          category_code=draft.category or "",
                          category_name=draft.category_name or "未知",
                          weight_kg=draft.weight_kg or 0.0,
                          address=draft.address or "", lat=draft.lat, lng=draft.lng,
                          pickup_window=draft.pickup_window or DEFAULT_PICKUP,
                          settlement_mode=draft.settlement_mode or "月结",
                          status="REJECTED", hazardous=hazardous)
            self.storage.save_order(order)
            result["replies"].append(
                "抱歉，您的信用校验未通过（评级 C），订单已挂起，"
                "将转交人工复核，我们会尽快联系您。")
            result["actions"].append({"type": "order_rejected", "reason": credit["note"]})
            return order

        # ② 结算规则 + 推荐引擎（历史交易规模 -> 定期/包年合作建议）
        settlement = draft.settlement_mode or self.erp.get_settlement_rule(contact)
        contact.settlement_mode = settlement
        self.storage.upsert_contact(contact)

        # ③ WMS 库位容量
        cap = self.wms.query_capacity()
        result["actions"].append({"type": "wms_capacity", **cap})

        # ④ 智能派单（动态运力匹配）
        plan = plan_dispatch(VEHICLES, draft.weight_kg or 0.0, draft.lat,
                             draft.lng, draft.pickup_window)
        if plan is None:
            order = Order(id=order_id, contact_id=contact.user_id,
                          contact_name=contact.display_name(),
                          category_code=draft.category or "",
                          category_name=draft.category_name or "未知",
                          weight_kg=draft.weight_kg or 0.0,
                          address=draft.address or "", lat=draft.lat, lng=draft.lng,
                          pickup_window=draft.pickup_window or DEFAULT_PICKUP,
                          settlement_mode=settlement, status="PENDING_DISPATCH",
                          hazardous=hazardous)
            self.storage.save_order(order)
            self.wecom.notify("调度主管", "运力不足需人工调度",
                              f"订单 {order_id} 无匹配车辆（重量 "
                              f"{draft.weight_kg or 0:,.0f}kg），请协调外协运力")
            result["replies"].append(
                "当前时段运力紧张，已为您登记并转交调度主管人工协调，"
                "我们会尽快与您确认上门时间。")
            result["actions"].append({"type": "manual_dispatch", "order_id": order_id})
            return order

        lock = self.wms.lock_vehicle(plan.vehicle.plate)
        result["actions"].append({"type": "vehicle_locked", **lock})

        # ⑤ 监管对接：生产性废旧金属实名登记自动上报
        reg = self.regulator.report_real_name(contact)
        contact.registered_no = reg["registered_no"]
        self.storage.upsert_contact(contact)
        result["actions"].append({"type": "regulator_report", **reg})

        # 危险废物 -> 转移联单
        manifest_no = ""
        if hazardous:
            m = self.regulator.generate_transfer_manifest(
                draft.category_name or "危险废物", draft.weight_kg or 0.0,
                plan.vehicle.plate)
            manifest_no = m["manifest_no"]
            result["actions"].append({"type": "transfer_manifest", **m})

        # ⑥ ERP 创建正式订单
        so = self.erp.create_order(draft)
        order = Order(
            id=order_id, contact_id=contact.user_id,
            contact_name=contact.display_name(),
            category_code=draft.category or "", category_name=draft.category_name or "未知",
            weight_kg=draft.weight_kg or 0.0, address=draft.address or "",
            lat=draft.lat, lng=draft.lng,
            pickup_window=draft.pickup_window or DEFAULT_PICKUP,
            settlement_mode=settlement, status="DISPATCHED",
            vehicle_plate=plan.vehicle.plate, eta_minutes=plan.eta_minutes,
            order_no=so["order_no"], hazardous=hazardous, manifest_no=manifest_no)
        self.storage.save_order(order)
        result["actions"].append({"type": "order_created", "order_no": so["order_no"]})

        # ⑦ 结算方案（周结自动触发对账单）
        if settlement == "周结":
            st = self.finance.trigger_statement(contact.user_id, "周结对账")
            self.storage.save_statement(st, contact.user_id)
            result["actions"].append({"type": "statement", **st})

        # ⑧ 双向通知（STEP04）：客户确认卡片 + 司机端任务
        reply = (f"✅ 订单已生成（单号 {so['order_no']}）\n"
                 f"• 品类：{order.category_name}，{order.weight_kg:,.0f} kg\n"
                 f"• 上门地址：{order.address}\n"
                 f"• 清运车辆：{plan.vehicle.plate}，预计 {plan.eta_minutes} 分钟内到达\n"
                 f"• 结算方式：{settlement}")
        if manifest_no:
            reply += f"\n• 危险废物转移联单：{manifest_no}"
        reply += "\n已通知司机出发，请保持电话畅通。"
        result["replies"].append(reply)
        self.wecom.notify(f"司机端-{plan.vehicle.plate}", "清运任务下发",
                          f"订单 {so['order_no']}：{order.category_name} "
                          f"{order.weight_kg:,.0f}kg @ {order.address}，"
                          f"导航路线已下发，ETA {plan.eta_minutes} 分钟")
        result["actions"].append({"type": "driver_notify", "plate": plan.vehicle.plate})
        return order

    # ---------- 行情 ----------
    @staticmethod
    def _price_quote(nlu: NLUResult) -> str:
        if nlu.category:
            cat = CATEGORY_BY_CODE.get(nlu.category)
            if cat:
                extra = ("该品类属危险废物，按环保要求专项处置。" if cat.hazardous
                         else "价格随行就市，大批量可议价。")
                return (f"今日{cat.name}报价：{cat.price_per_ton:,.0f} 元/吨。{extra}")
        lines = ["今日回收参考报价（元/吨）："]
        lines += [f"  {c.describe()}" for c in CATEGORY_BY_CODE.values()]
        lines.append("价格随行就市，最终以现场过磅为准。")
        return "\n".join(lines)

    # ---------- 售后 ----------
    def _route_after_sales(self, contact: Contact, text: str, nlu: NLUResult,
                           result: dict) -> None:
        open_tickets = [t for t in self.storage.list_tickets()
                        if t.contact_id == contact.user_id and t.status != "CLOSED"]

        # 已有工单时的续接（状态查询 / 证据补充）
        if open_tickets and nlu.issue is None:
            t = open_tickets[0]
            result["replies"].append(
                f"您的工单 {t.id}（{t.issue}·{t.level}级）当前状态：{t.status}。"
                f"如需补充证据，请发送监控视频或单据照片。")
            if any(k in text for k in _EVIDENCE_HINTS):
                self.after_sales.add_evidence(t.id, "证据补充：" + text)
                result["replies"].append("已补充证据并更新工单，质检小组将尽快核查。")
                result["actions"].append({"type": "evidence_added", "ticket_id": t.id})
            return

        issue = nlu.issue
        if issue is None:
            if any(k in text for k in ("谢谢", "感谢", "收到", "好的", "行")):
                result["replies"].append("感谢您的反馈！如还有其他问题，随时找我。")
                return
            result["replies"].append(
                "请问具体遇到了什么问题？如重量争议、漏收错收、发票、"
                "货款结算等，我会为您建单处理。")
            return
        orders = self.storage.list_orders()
        order = next((o for o in orders if o.contact_id == contact.user_id), None)
        ticket = self.after_sales.create_ticket(
            contact.user_id, contact.display_name(),
            order.id if order else "N/A", issue)
        result["data"]["ticket_id"] = ticket.id
        sla = SLA_MATRIX[ticket.level]
        result["replies"].append(
            f"非常抱歉给您带来不便！已为您生成售后工单"
            f"（单号 {ticket.id}，{issue}·{ticket.level}级）。\n"
            f"我们承诺 {sla['response_hours']} 小时内响应、"
            f"{sla['deadline_days']} 个工作日内闭环处置。\n"
            f"为加速处理，请补充相关证据（如过磅照片、出库单、监控视频等）。")
        if any(k in text for k in _EVIDENCE_HINTS):
            self.after_sales.add_evidence(ticket.id, "客户自述证据：" + text)
            result["replies"].append("已收到您的证据信息并挂载至工单附件。")
        result["actions"].append({"type": "ticket_created", "ticket_id": ticket.id,
                                  "level": ticket.level})

    # ---------- 售后对外方法（供管理后台/演示调用） ----------
    def compensate_ticket(self, ticket_id: str, amount: float):
        t = self.after_sales.compensate(ticket_id, amount)
        if t:
            self.wecom.notify(t.contact_name, "补偿方案已确认",
                              f"工单 {t.id} 补偿 {amount:,.2f} 元，"
                              f"凭证 {t.voucher_no}，随货款结算")
        return t

    def close_ticket(self, ticket_id: str, satisfaction: int = 0):
        return self.after_sales.close(ticket_id, satisfaction)

    # ---------- 回收机 IoT 自助闭环（对外方法） ----------
    def machine_scan(self, machine_id: str, user_id: str) -> dict:
        return self.machine.scan(machine_id, user_id)

    def machine_deposit(self, session_id: str, category: str,
                        weight_kg: float) -> dict:
        return self.machine.deposit(session_id, category, weight_kg)

    def machine_settle(self, session_id: str) -> dict:
        return self.machine.settle(session_id)

    def machines(self) -> list:
        return self.machine.machines()

    def machine_sessions(self) -> list:
        return self.machine.sessions()

    # ---------- LLM 状态 ----------
    def llm_info(self) -> dict:
        return {
            "enabled": self.llm.available,
            "model": self.llm.model,
            "base_url": self.llm.base_url,
        }

    # ---------- 汇总 ----------
    def sla_check(self):
        return self.after_sales.check_sla_escalations()

    def review_report(self) -> str:
        return self.after_sales.review_report()

    def stats(self) -> dict:
        return {
            "contacts": len(self.storage.list_contacts()),
            "orders": len(self.storage.list_orders()),
            "tickets": len(self.storage.list_tickets()),
            "risk_events": len(self.storage.list_risk_events()),
            "machine_sessions": len(self.storage.list_machine_sessions()),
            "llm": self.llm.available,
        }

    @staticmethod
    def _greeting() -> str:
        return ("您好，我是资源回收智能助手\n"
                "可以帮您：\n"
                "  1) 下单回收（告诉我品类、重量、地址即可）\n"
                "  2) 查询今日回收行情\n"
                "  3) 售后咨询（重量争议、漏收错收、发票等）\n"
                "  4) 了解合作模式、结算周期与合规要求")
