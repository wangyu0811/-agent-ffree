# -*- coding: utf-8 -*-
"""SQLite 持久化存储：联系人 / 订单 / 工单 / 风控事件 / 满意度 / 磅单 / 对账单 / 回收机会话。

线程安全：连接允许跨线程使用（check_same_thread=False），写操作统一加锁，
供 ThreadingHTTPServer 等多线程入口使用。
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .config import DB_PATH
from .models import Contact, MachineSession, Order, RiskEvent, Ticket


def _contact_from_row(r) -> Optional[Contact]:
    if r is None:
        return None
    return Contact(
        user_id=r["user_id"], name=r["name"] or "", phone=r["phone"] or "",
        credit_rating=r["credit_rating"] or "A",
        settlement_mode=r["settlement_mode"] or "月结",
        contract_mode=r["contract_mode"] or "单次",
        address=r["address"] or "", lat=r["lat"] or 0.0, lng=r["lng"] or 0.0,
        registered_no=r["registered_no"] or "",
    )


def _order_from_row(r) -> Optional[Order]:
    if r is None:
        return None
    return Order(
        id=r["id"], contact_id=r["contact_id"], contact_name=r["contact_name"],
        category_code=r["category_code"], category_name=r["category_name"],
        weight_kg=r["weight_kg"], address=r["address"], lat=r["lat"], lng=r["lng"],
        pickup_window=r["pickup_window"], settlement_mode=r["settlement_mode"],
        status=r["status"], vehicle_plate=r["vehicle_plate"] or "",
        eta_minutes=r["eta_minutes"] or 0, order_no=r["order_no"] or "",
        hazardous=bool(r["hazardous"]), manifest_no=r["manifest_no"] or "",
        created_at=r["created_at"],
    )


def _ticket_from_row(r) -> Optional[Ticket]:
    if r is None:
        return None
    return Ticket(
        id=r["id"], contact_id=r["contact_id"], contact_name=r["contact_name"],
        order_id=r["order_id"], issue=r["issue"], level=r["level"],
        status=r["status"], response_deadline_ts=r["response_deadline_ts"],
        resolve_deadline_ts=r["resolve_deadline_ts"],
        escalated=bool(r["escalated"]),
        evidence=json.loads(r["evidence"]) if r["evidence"] else [],
        compensation_amount=r["compensation_amount"] or 0.0,
        voucher_no=r["voucher_no"] or "", satisfaction=r["satisfaction"] or 0,
        created_at=r["created_at"],
    )


class Storage:
    def __init__(self, db_path=None):
        self.db_path = Path(db_path) if db_path else DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _write(self, sql: str, params=()) -> None:
        """加锁执行写操作并提交。"""
        with self._lock:
            self.conn.execute(sql, params)
            self.conn.commit()

    def _init_schema(self) -> None:
        with self._lock:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS contacts (
                    user_id TEXT PRIMARY KEY, name TEXT, phone TEXT, credit_rating TEXT,
                    settlement_mode TEXT, contract_mode TEXT, address TEXT,
                    lat REAL, lng REAL, registered_no TEXT
                );
                CREATE TABLE IF NOT EXISTS orders (
                    id TEXT PRIMARY KEY, contact_id TEXT, contact_name TEXT,
                    category_code TEXT, category_name TEXT, weight_kg REAL,
                    address TEXT, lat REAL, lng REAL, pickup_window TEXT,
                    settlement_mode TEXT, status TEXT, vehicle_plate TEXT,
                    eta_minutes INTEGER, order_no TEXT, hazardous INTEGER,
                    manifest_no TEXT, created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS tickets (
                    id TEXT PRIMARY KEY, contact_id TEXT, contact_name TEXT,
                    order_id TEXT, issue TEXT, level TEXT, status TEXT,
                    response_deadline_ts REAL, resolve_deadline_ts REAL,
                    escalated INTEGER, evidence TEXT, compensation_amount REAL,
                    voucher_no TEXT, satisfaction INTEGER, created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS risk_events (
                    id TEXT PRIMARY KEY, user_id TEXT, text TEXT, rule TEXT,
                    level TEXT, action TEXT, device_fingerprint TEXT, ip TEXT,
                    created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id TEXT,
                    score INTEGER, note TEXT
                );
                CREATE TABLE IF NOT EXISTS receipts (
                    id TEXT PRIMARY KEY, order_id TEXT, weight_kg REAL,
                    scale_serial TEXT, anti_tamper_hash TEXT, created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS statements (
                    id TEXT PRIMARY KEY, contact_id TEXT, period TEXT,
                    status TEXT, created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS machine_sessions (
                    id TEXT PRIMARY KEY, machine_id TEXT, user_id TEXT,
                    items TEXT, total_weight REAL, total_earnings REAL,
                    status TEXT, tx_no TEXT, receipt_no TEXT, created_at TEXT
                );
                """
            )
            self.conn.commit()

    # ---------- contacts ----------
    def upsert_contact(self, c: Contact) -> None:
        self._write(
            """INSERT OR REPLACE INTO contacts
               (user_id, name, phone, credit_rating, settlement_mode, contract_mode,
                address, lat, lng, registered_no)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (c.user_id, c.name, c.phone, c.credit_rating, c.settlement_mode,
             c.contract_mode, c.address, c.lat, c.lng, c.registered_no),
        )

    def get_contact(self, user_id: str) -> Optional[Contact]:
        with self._lock:
            r = self.conn.execute("SELECT * FROM contacts WHERE user_id=?",
                                  (user_id,)).fetchone()
        return _contact_from_row(r)

    def list_contacts(self) -> List[Contact]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM contacts ORDER BY user_id").fetchall()
        return [_contact_from_row(r) for r in rows]

    # ---------- orders ----------
    def save_order(self, o: Order) -> None:
        self._write(
            """INSERT OR REPLACE INTO orders
               (id, contact_id, contact_name, category_code, category_name,
                weight_kg, address, lat, lng, pickup_window, settlement_mode,
                status, vehicle_plate, eta_minutes, order_no, hazardous,
                manifest_no, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (o.id, o.contact_id, o.contact_name, o.category_code, o.category_name,
             o.weight_kg, o.address, o.lat, o.lng, o.pickup_window,
             o.settlement_mode, o.status, o.vehicle_plate, o.eta_minutes,
             o.order_no, int(o.hazardous), o.manifest_no, o.created_at),
        )

    def get_order(self, order_id: str) -> Optional[Order]:
        with self._lock:
            r = self.conn.execute("SELECT * FROM orders WHERE id=?",
                                  (order_id,)).fetchone()
        return _order_from_row(r)

    def list_orders(self) -> List[Order]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM orders ORDER BY created_at DESC").fetchall()
        return [_order_from_row(r) for r in rows]

    # ---------- tickets ----------
    def save_ticket(self, t: Ticket) -> None:
        self._write(
            """INSERT OR REPLACE INTO tickets
               (id, contact_id, contact_name, order_id, issue, level, status,
                response_deadline_ts, resolve_deadline_ts, escalated, evidence,
                compensation_amount, voucher_no, satisfaction, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (t.id, t.contact_id, t.contact_name, t.order_id, t.issue, t.level,
             t.status, t.response_deadline_ts, t.resolve_deadline_ts,
             int(t.escalated), json.dumps(t.evidence, ensure_ascii=False),
             t.compensation_amount, t.voucher_no, t.satisfaction, t.created_at),
        )

    def get_ticket(self, ticket_id: str) -> Optional[Ticket]:
        with self._lock:
            r = self.conn.execute("SELECT * FROM tickets WHERE id=?",
                                  (ticket_id,)).fetchone()
        return _ticket_from_row(r)

    def list_tickets(self, status: Optional[str] = None) -> List[Ticket]:
        with self._lock:
            if status:
                rows = self.conn.execute(
                    "SELECT * FROM tickets WHERE status=? ORDER BY created_at DESC",
                    (status,)).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM tickets ORDER BY created_at DESC").fetchall()
        return [_ticket_from_row(r) for r in rows]

    # ---------- risk events ----------
    def save_risk_event(self, r: RiskEvent) -> None:
        self._write(
            """INSERT OR REPLACE INTO risk_events
               (id, user_id, text, rule, level, action, device_fingerprint, ip, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (r.id, r.user_id, r.text, r.rule, r.level, r.action,
             r.device_fingerprint, r.ip, r.created_at),
        )

    def list_risk_events(self) -> List[RiskEvent]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM risk_events ORDER BY created_at DESC").fetchall()
        return [
            RiskEvent(id=x["id"], user_id=x["user_id"], text=x["text"],
                      rule=x["rule"], level=x["level"], action=x["action"],
                      device_fingerprint=x["device_fingerprint"], ip=x["ip"],
                      created_at=x["created_at"])
            for x in rows
        ]

    # ---------- machine sessions ----------
    def save_machine_session(self, s: MachineSession) -> None:
        self._write(
            """INSERT OR REPLACE INTO machine_sessions
               (id, machine_id, user_id, items, total_weight, total_earnings,
                status, tx_no, receipt_no, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (s.id, s.machine_id, s.user_id,
             json.dumps(s.items, ensure_ascii=False),
             s.total_weight, s.total_earnings, s.status, s.tx_no,
             s.receipt_no, s.created_at),
        )

    def get_machine_session(self, session_id: str) -> Optional[MachineSession]:
        with self._lock:
            r = self.conn.execute("SELECT * FROM machine_sessions WHERE id=?",
                                  (session_id,)).fetchone()
        if r is None:
            return None
        return MachineSession(
            id=r["id"], machine_id=r["machine_id"], user_id=r["user_id"],
            items=json.loads(r["items"]) if r["items"] else [],
            total_weight=r["total_weight"] or 0.0,
            total_earnings=r["total_earnings"] or 0.0,
            status=r["status"], tx_no=r["tx_no"] or "",
            receipt_no=r["receipt_no"] or "", created_at=r["created_at"],
        )

    def list_machine_sessions(self) -> List[MachineSession]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM machine_sessions ORDER BY created_at DESC").fetchall()
        return [self.get_machine_session(x["id"]) for x in rows]

    # ---------- feedback / receipts / statements ----------
    def save_feedback(self, ticket_id: str, score: int, note: str = "") -> None:
        self._write("INSERT INTO feedback (ticket_id, score, note) VALUES (?,?,?)",
                    (ticket_id, score, note))

    def save_receipt(self, receipt: dict, order_id: str) -> None:
        self._write(
            """INSERT OR REPLACE INTO receipts
               (id, order_id, weight_kg, scale_serial, anti_tamper_hash, created_at)
               VALUES (?,?,?,?,?,?)""",
            (receipt["receipt_no"], order_id, receipt["weight_kg"],
             receipt["scale_serial"], receipt["anti_tamper_hash"],
             datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )

    def save_statement(self, st: dict, contact_id: str) -> None:
        self._write(
            "INSERT OR REPLACE INTO statements (id, contact_id, period, status, created_at) "
            "VALUES (?,?,?,?,?)",
            (st["statement_no"], contact_id, st["period"], st["status"],
             datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )

    def close(self) -> None:
        with self._lock:
            self.conn.close()
