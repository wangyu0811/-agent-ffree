# -*- coding: utf-8 -*-
"""CLI 交互入口。运行：python -m recycling_agent.cli

支持多端中的"CLI/Web 管理后台"接入方式，用于快速体验完整业务流。
"""
from __future__ import annotations

import argparse
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from .agent import ResourceAgent

BANNER = """
============================================================
  资源回收 Agent 系统（演示版）
  基于《资源回收Agent系统设计方案》实现
  输入“帮助”查看功能；/quit 退出
============================================================
"""


def _print_result(prefix: str, r: dict) -> None:
    for line in r["replies"]:
        print(f"{prefix} {line}")
    for a in r["actions"]:
        print(f"      [系统动作] {a}")


def main() -> None:
    p = argparse.ArgumentParser(description="资源回收 Agent CLI")
    p.add_argument("--db", default="", help="SQLite 数据库路径（默认 data/recycle.db）")
    p.add_argument("--user", default="cli_user", help="模拟用户 ID")
    args = p.parse_args()

    agent = ResourceAgent(args.db or None)
    print(BANNER)
    llm = agent.llm_info()
    if llm["enabled"]:
        print(f"LLM 意图识别：已启用（{llm['model']}）")
    else:
        print("LLM 意图识别：未配置（使用规则引擎），"
              "设置环境变量 RECYCLE_LLM_API_KEY 可启用")
    print(f"当前用户：{args.user}（共 {agent.stats()['contacts']} 个联系人）")

    while True:
        try:
            text = input("你  > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见！")
            break
        if not text:
            continue
        if text == "/quit" or text == "/exit":
            print("再见！")
            break
        if text == "/reset":
            agent.dialogs.pop(args.user, None)
            print("Agent > 已重置当前对话状态。")
            continue
        if text == "/orders":
            for o in agent.storage.list_orders():
                print(f"  {o.id} {o.category_name} {o.weight_kg:,.0f}kg "
                      f"[{o.status}] 车 {o.vehicle_plate or '-'} ETA {o.eta_minutes}min")
            continue
        if text == "/tickets":
            for t in agent.storage.list_tickets():
                print(f"  {t.id} {t.issue}·{t.level}级 [{t.status}] "
                      f"满意度 {t.satisfaction if t.satisfaction else '-'}")
            continue
        if text == "/risk":
            for e in agent.storage.list_risk_events():
                print(f"  {e.created_at} [{e.level}] {e.rule} 动作={e.action} "
                      f"指纹={e.device_fingerprint} 用户={e.user_id}")
            continue
        if text == "/sla":
            notes = agent.sla_check()
            print("Agent > SLA 巡检完成：" + ("无超时工单。" if not notes else ""))
            for n in notes:
                print(f"      [升级] {n}")
            continue
        if text == "/report":
            print(agent.review_report())
            continue
        if text == "/stats":
            print(f"Agent > 统计：{agent.stats()}")
            continue
        if text == "/llm":
            info = agent.llm_info()
            if info["enabled"]:
                print(f"Agent > LLM 意图识别：已启用（{info['model']} @ {info['base_url']}）")
            else:
                print("Agent > LLM 意图识别：未配置（使用规则引擎）")
                print("       启用方法：编辑项目根目录 llm_config.json 填入 api_key，")
                print("       或设置环境变量 RECYCLE_LLM_API_KEY")
            continue
        if text == "/machines":
            for m in agent.machines():
                print(f"  {m['machine_id']} {m['location']} [{m['status']}]")
            for s in agent.machine_sessions():
                print(f"  会话 {s['id']} {s['machine_id']} 用户 {s['user_id']} "
                      f"{s['total_weight']}kg 收益{s['total_earnings']:.2f} [{s['status']}]")
            continue
        if text == "/help":
            print(("命令：/orders /tickets /risk /machines /sla /report /stats "
                   "/llm /reset /quit"))
            continue

        r = agent.handle_message(args.user, text, channel="cli")
        _print_result("Agent >", r)


if __name__ == "__main__":
    main()
