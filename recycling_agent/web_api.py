# -*- coding: utf-8 -*-
"""可选 FastAPI Web 接口（多端统一接入 API 网关的演示实现）。

运行方式（需先安装 fastapi uvicorn）：
    python -m recycling_agent.web_api          # 启动于 http://127.0.0.1:8000
或：
    uvicorn recycling_agent.web_api:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

try:  # 依赖缺失时给出友好提示
    from fastapi import FastAPI
    from pydantic import BaseModel
except ImportError:
    raise SystemExit("缺少依赖 fastapi / uvicorn，请先执行: pip install fastapi uvicorn")

from .agent import ResourceAgent
from .models import Order, RiskEvent, Ticket

app = FastAPI(title="资源回收 Agent 系统 API", version="0.1.0")
agent = ResourceAgent()


class ChatRequest(BaseModel):
    user_id: str
    text: str
    channel: str = "web"
    device_fingerprint: str = ""
    ip: str = "127.0.0.1"


@app.post("/api/messages")
def chat(req: ChatRequest):
    """统一消息入口：多端（Web/APP/小程序/IoT）共用。"""
    return agent.handle_message(
        req.user_id, req.text, channel=req.channel,
        device_fingerprint=req.device_fingerprint or None, ip=req.ip)


@app.get("/api/orders")
def orders():
    return [o.__dict__ for o in agent.storage.list_orders()]


@app.get("/api/tickets")
def tickets():
    return [t.__dict__ for t in agent.storage.list_tickets()]


@app.get("/api/risk-events")
def risk_events():
    return [e.__dict__ for e in agent.storage.list_risk_events()]


@app.get("/api/review-report")
def review_report():
    return {"report": agent.review_report()}


@app.get("/api/stats")
def stats():
    return agent.stats()


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "resource-recycling-agent"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
