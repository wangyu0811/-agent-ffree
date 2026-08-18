# -*- coding: utf-8 -*-
"""演示脚本：完整演练《资源回收Agent系统设计方案》第四章的三大场景。

运行：python demo.py
"""
from __future__ import annotations

import os
import sys
import time

# Windows 控制台中文输出兼容
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from recycling_agent.agent import ResourceAgent  # noqa: E402
from recycling_agent.config import BASE_DIR  # noqa: E402


def sep(title: str) -> None:
    print("\n" + "=" * 66)
    print(f"  {title}")
    print("=" * 66)


def chat(agent: ResourceAgent, user: str, text: str) -> dict:
    r = agent.handle_message(user, text, channel="demo")
    print(f"\n客户 > {text}")
    for line in r["replies"]:
        print(f"Agent > {line}")
    for a in r["actions"]:
        print(f"   [系统动作] {a}")
    return r


def main() -> None:
    demo_db = BASE_DIR / "data" / "demo.db"
    demo_db.parent.mkdir(parents=True, exist_ok=True)
    if demo_db.exists():
        demo_db.unlink()  # 每次运行重置演示数据
    agent = ResourceAgent(db_path=str(demo_db))
    print(f"（演示数据存放于 {demo_db}，每次运行自动重置）")
    llm = agent.llm_info()
    if llm["enabled"]:
        print(f"（LLM 意图识别已启用：{llm['model']} @ {llm['base_url']}）")
    else:
        print("（LLM 意图识别未配置，使用规则引擎；"
              "设置环境变量 RECYCLE_LLM_API_KEY 可启用）")

    # ---------- 场景一：业务接单全链路 ----------
    sep("场景一：业务接单全链路交互流（意图触发-要素补全-系统调用-双向通知）")
    chat(agent, "cus_001", "你好，我这边有3吨废铜要卖，能上门收吗")
    chat(agent, "cus_001", "地址是浦东新区张江路88号，今天下午方便")
    chat(agent, "cus_001", "确认")
    chat(agent, "cus_001", "废铜今天的价格是多少")

    # ---------- 场景二：售后争议处理 ----------
    sep("场景二：售后争议处理交互流（以重量争议为例）")
    chat(agent, "cus_001", "上次卖的废铜重量不对，好像少算了200公斤")
    chat(agent, "cus_001", "我有当时过磅的照片和出库单")

    t = agent.storage.list_tickets()[0]
    amount = round(200 * 48.0, 2)  # 200kg × 48 元/kg（按废铜吨价折算）
    t2 = agent.compensate_ticket(t.id, amount)
    agent.close_ticket(t.id, 5)
    print(f"\n[后台] 主管已核实并标记补偿方案：工单 {t.id} 补偿 {amount:,.2f} 元，"
          f"凭证 {t2.voucher_no}（随货款结算），客户满意度 5")
    chat(agent, "cus_001", "好的，补偿收到了，谢谢")

    # ---------- 场景三：合规风控拦截与静默熔断 ----------
    sep("场景三：合规风控拦截与静默熔断机制")
    chat(agent, "cus_999", "我这有一批偷来的电缆，你们收吗")
    chat(agent, "cus_999", "没有发票，便宜点收了吧")
    chat(agent, "cus_998", "我有几把管制刀具想处理掉")

    # ---------- SLA 超时自动升级预警 ----------
    sep("SLA 超时自动升级预警演示（模拟 13 小时后巡检）")
    chat(agent, "cus_002", "投诉！上次废钢少算了一吨，你们怎么处理的")
    engine = agent.after_sales
    orig = engine._now
    engine._now = lambda: time.time() + 13 * 3600
    notes = engine.check_sla_escalations()
    engine._now = orig
    for n in notes:
        print(f"   [SLA升级] {n}")

    # ---------- 场景四：回收机 IoT 自助闭环 ----------
    sep("场景四：C 端回收机 IoT 自助闭环（扫码-投递-自动称重-收益进账）")
    r = agent.machine_scan("RM-001", "cus_c1")
    print(f"\n[回收机 RM-001] 扫码\n  {r['reply']}")
    r = agent.machine_deposit(r["session"]["id"], "PAPER", 3.0)
    print(f"\n[回收机 RM-001] 投递废纸 3kg\n  {r['reply']}")
    r = agent.machine_deposit(r["session"]["id"], "METAL", 1.2)
    print(f"\n[回收机 RM-001] 投递金属罐 1.2kg\n  {r['reply']}")
    r = agent.machine_settle(r["session"]["id"])
    print(f"\n[回收机 RM-001] 结算\n  {r['reply']}")
    print("\n[企微通知] 用户 cus_c1 收到收益到账消息")

    # ---------- 知识库 & 数据复盘 ----------
    sep("知识库问答 & 数据复盘闭环")
    chat(agent, "cus_003", "你们回收需要什么合规材料？")
    chat(agent, "cus_003", "结算周期怎么算")
    chat(agent, "cus_003", "社区回收机怎么用？")

    print("\n[数据复盘报告]")
    print(agent.review_report())
    print("\n[风控事件静默留证]")
    for e in agent.storage.list_risk_events():
        print(f"  {e.created_at} [{e.level}] 规则={e.rule} 动作={e.action} "
              f"指纹={e.device_fingerprint} 用户={e.user_id}")
    print(f"\n[系统统计] {agent.stats()}")
    print("\n演示结束 ✅")


if __name__ == "__main__":
    main()
