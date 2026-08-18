# -*- coding: utf-8 -*-
"""核心功能测试（纯标准库，可直接运行，也兼容 pytest）。

运行方式：
    python tests/test_agent.py        # 直接运行
    python -m pytest tests -q         # 若已安装 pytest
"""
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from recycling_agent.agent import ResourceAgent
from recycling_agent.compliance import ComplianceEngine
from recycling_agent.config import BASE_DIR, VEHICLES
from recycling_agent.dispatch import plan_dispatch
from recycling_agent.llm import LLMIntentionEngine
from recycling_agent.nlu import parse


def _make_agent():
    """每个测试使用独立的内存数据库，无需落盘。"""
    return ResourceAgent(db_path=":memory:")


# ---------- NLU ----------
def test_nlu_weight():
    assert parse("3吨废铜").weight_kg == 3000.0
    assert parse("卖500公斤废铝").weight_kg == 500.0
    assert parse("三吨废铁").weight_kg == 3000.0


def test_nlu_category():
    assert parse("卖废铝").category == "AL"
    assert parse("废纸多少钱").category == "PAPER"


def test_nlu_address():
    r = parse("地址是浦东新区张江路88号")
    assert r.address == "浦东新区张江路88号"
    assert r.lat != 0.0 and r.lng != 0.0


def test_nlu_issue():
    r = parse("上次重量不对，少算了")
    assert r.intent == "AFTER_SALES"
    assert r.issue == "重量争议"


# ---------- 合规风控 ----------
def test_compliance_medium():
    hit = ComplianceEngine().scan("有一批偷来的电缆")
    assert hit is not None and hit.level == "MEDIUM"


def test_compliance_high():
    hit = ComplianceEngine().scan("管制刀具")
    assert hit is not None and hit.level == "HIGH"


def test_risk_blocks_order():
    agent = _make_agent()
    r = agent.handle_message("u2", "我这有一批偷来的电缆，你们收吗")
    assert r["risk"] == "MEDIUM"
    assert agent.storage.list_orders() == []


# ---------- 接单状态机 -> 订单 ----------
def test_order_flow():
    agent = _make_agent()
    r1 = agent.handle_message("u1", "我这边有3吨废铜要卖")
    assert any("地址" in x for x in r1["replies"])

    r2 = agent.handle_message("u1", "地址是浦东新区张江路88号，今天下午")
    assert any("确认" in x for x in r2["replies"])

    r3 = agent.handle_message("u1", "确认")
    assert r3["data"].get("order")

    orders = agent.storage.list_orders()
    assert len(orders) == 1
    assert orders[0].status == "DISPATCHED"
    assert orders[0].vehicle_plate
    assert orders[0].order_no


def test_order_high_weight_no_vehicle():
    """9 吨废钢（9000kg）超出最大运力 8 吨 -> 转人工调度。"""
    agent = _make_agent()
    agent.handle_message("u5", "有9吨废钢要卖，地址在静安区南京西路100号")
    agent.handle_message("u5", "确认")
    orders = agent.storage.list_orders()
    assert orders and orders[0].status == "PENDING_DISPATCH"


# ---------- 派单 ----------
def test_dispatch_no_capacity():
    assert plan_dispatch(VEHICLES, 9000.0, 31.23, 121.47) is None
    assert plan_dispatch(VEHICLES, 2000.0, 31.23, 121.47) is not None


# ---------- 售后 SLA ----------
def test_sla_escalation():
    agent = _make_agent()
    t = agent.after_sales.create_ticket("u3", "张三", "N/A", "重量争议")
    engine = agent.after_sales
    orig = engine._now
    engine._now = lambda: time.time() + 13 * 3600
    notes = engine.check_sla_escalations()
    engine._now = orig
    assert notes and t.id in notes[0]
    t2 = agent.storage.get_ticket(t.id)
    assert t2.escalated and t2.level == "复杂"


def test_ticket_lifecycle():
    agent = _make_agent()
    t = agent.after_sales.create_ticket("u4", "李四", "N/A", "发票问题")
    assert t.level == "常规"
    agent.after_sales.add_evidence(t.id, "单据照片")
    agent.after_sales.compensate(t.id, 100.0)
    t2 = agent.after_sales.close(t.id, 5)
    assert t2.status == "CLOSED" and t2.satisfaction == 5
    assert t2.voucher_no


# ---------- 知识库 ----------
def test_knowledge_base():
    agent = _make_agent()
    r = agent.handle_message("u6", "结算周期怎么算")
    assert any("结算" in x for x in r["replies"])


# ---------- LLM 意图识别 ----------
class _FakeLLM:
    """模拟可用且返回固定 JSON 的 LLM 引擎。"""
    available = True

    def __init__(self, data):
        self._data = data

    def parse(self, text):
        return self._data


def test_llm_extract_json():
    assert LLMIntentionEngine._extract_json(
        '```json\n{"intent": "ORDER_CREATE"}\n```') == {"intent": "ORDER_CREATE"}
    assert LLMIntentionEngine._extract_json(
        '好的，解析结果：{"intent": "ORDER_INQUIRY"} 结束') == {"intent": "ORDER_INQUIRY"}
    assert LLMIntentionEngine._extract_json("no json here") is None


def test_llm_parse_override():
    fake = _FakeLLM({"intent": "ORDER_CREATE", "category_code": "CU",
                     "category_name": "废铜", "weight_kg": 3000,
                     "address": "浦东新区张江路88号", "pickup_window": "今天下午",
                     "settlement_mode": None, "issue": None})
    r = parse("帮我收废铜", llm=fake)
    assert r.intent == "ORDER_CREATE"
    assert r.category == "CU" and r.weight_kg == 3000.0
    assert r.address == "浦东新区张江路88号"
    assert r.lat != 0.0


def test_llm_fallback_to_rule():
    class _DownLLM:
        available = True

        def parse(self, text):
            return None  # 模拟 LLM 调用失败

    r = parse("3吨废铜", llm=_DownLLM())
    assert r.weight_kg == 3000.0
    assert r.category == "CU"


def test_llm_invalid_fields_ignored():
    fake = _FakeLLM({"intent": "NOT_REAL", "category_code": "XYZ",
                     "weight_kg": "abc", "issue": "胡说八道"})
    r = parse("随便", llm=fake)
    assert r.intent == "FALLBACK"
    assert r.category is None and r.weight_kg is None and r.issue is None


# ---------- 回收机 IoT 自助闭环 ----------
def test_machine_flow():
    agent = _make_agent()
    r = agent.machine_scan("RM-001", "c1")
    assert r["ok"] and r["session"]["status"] == "SCANNED"
    sid = r["session"]["id"]

    r = agent.machine_deposit(sid, "PAPER", 3.0)
    assert r["ok"] and r["session"]["total_earnings"] == 2.4  # 3kg × 0.8

    r = agent.machine_deposit(sid, "METAL", 1.2)
    assert r["ok"] and round(r["session"]["total_earnings"], 2) == 2.4 + 8.4

    r = agent.machine_settle(sid)
    assert r["ok"] and r["session"]["status"] == "SETTLED"
    assert r["session"]["tx_no"] and r["session"]["receipt_no"]

    # 重复结算应失败
    r = agent.machine_settle(sid)
    assert not r["ok"]


def test_machine_bad_input():
    agent = _make_agent()
    assert not agent.machine_scan("RM-999", "c1")["ok"]
    assert not agent.machine_scan("RM-003", "c1")["ok"]  # MAINTENANCE 状态
    r = agent.machine_scan("RM-001", "c1")
    assert not agent.machine_deposit(r["session"]["id"], "NOPE", 1.0)["ok"]
    assert not agent.machine_settle("no-such-session")["ok"]


# ---------- 运行入口 ----------
if __name__ == "__main__":
    tests = [(k, v) for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS  {name}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {name}: {e}")
            traceback.print_exc()
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    raise SystemExit(1 if failed else 0)
