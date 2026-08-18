# -*- coding: utf-8 -*-
"""零依赖 Web 服务：静态前端页面 + JSON API（纯标准库 http.server，无需 fastapi）。

运行：python -m recycling_agent.web_server [--port 8001]
打开 http://127.0.0.1:8001 体验：对话 / 订单 / 工单 / 风控事件 / 回收机 IoT 演示。
"""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .agent import ResourceAgent

STATIC_DIR = Path(__file__).resolve().parent / "static"
agent = ResourceAgent()  # 模块级实例（import 与直接运行时共用）


class Handler(BaseHTTPRequestHandler):
    server_version = "RecycleAgent/0.1"

    # ---------- 工具 ----------
    def _json(self, obj, code: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _html(self, name: str) -> None:
        try:
            content = (STATIC_DIR / name).read_bytes()
        except FileNotFoundError:
            self.send_error(404, "not found")
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            data = {}
        return data if isinstance(data, dict) else {}

    # ---------- 路由 ----------
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._html("index.html")
        if path == "/api/health":
            return self._json({"status": "ok", "service": "resource-recycling-agent"})
        if path == "/api/orders":
            return self._json([o.__dict__ for o in agent.storage.list_orders()])
        if path == "/api/tickets":
            return self._json([t.__dict__ for t in agent.storage.list_tickets()])
        if path == "/api/risk-events":
            return self._json([e.__dict__ for e in agent.storage.list_risk_events()])
        if path == "/api/machines":
            return self._json(agent.machines())
        if path == "/api/machine-sessions":
            return self._json(agent.machine_sessions())
        if path == "/api/review-report":
            return self._json({"report": agent.review_report()})
        if path == "/api/stats":
            return self._json({**agent.stats(), "llm_info": agent.llm_info()})
        self.send_error(404, "not found")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        data = self._body()
        if path == "/api/messages":
            return self._json(agent.handle_message(
                str(data.get("user_id") or "web_user"),
                str(data.get("text") or ""),
                channel=str(data.get("channel") or "web"),
                device_fingerprint=data.get("device_fingerprint") or None,
                ip=self.client_address[0]))
        if path == "/api/machine/scan":
            return self._json(agent.machine_scan(
                str(data.get("machine_id") or ""),
                str(data.get("user_id") or "web_user")))
        if path == "/api/machine/deposit":
            return self._json(agent.machine_deposit(
                str(data.get("session_id") or ""),
                str(data.get("category") or ""),
                float(data.get("weight_kg") or 0)))
        if path == "/api/machine/settle":
            return self._json(agent.machine_settle(str(data.get("session_id") or "")))
        self._json({"error": "not found"}, 404)

    def log_message(self, fmt, *args):  # 精简请求日志
        sys.stderr.write("[web] %s\n" % (fmt % args))


def main() -> None:
    import argparse
    p = argparse.ArgumentParser(description="资源回收 Agent Web（零依赖）")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8001)
    p.add_argument("--db", default="", help="SQLite 数据库路径")
    args = p.parse_args()

    global agent
    agent = ResourceAgent(args.db or None)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"资源回收 Agent Web 已启动：http://{args.host}:{args.port} （Ctrl+C 退出）")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
