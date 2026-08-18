# -*- coding: utf-8 -*-
"""NLU 意图识别与实体抽取（对应设计方案第二章：NLU 意图识别引擎）。

将非结构化客户咨询 -> 标准化订单要素：
    废料品类 / 预估重量 / 地理坐标 / 上门时间 / 结算方式
"""
from __future__ import annotations

import re
import zlib
from dataclasses import dataclass, field
from typing import Optional

from .config import BASE_LOCATION, CATEGORIES, CATEGORY_BY_CODE

INTENT_ORDER_CREATE = "ORDER_CREATE"
INTENT_ORDER_INQUIRY = "ORDER_INQUIRY"
INTENT_AFTER_SALES = "AFTER_SALES"
INTENT_KNOWLEDGE = "KNOWLEDGE"
INTENT_GREETING = "GREETING"
INTENT_FALLBACK = "FALLBACK"

INTENT_NAMES = {
    INTENT_ORDER_CREATE: "业务接单",
    INTENT_ORDER_INQUIRY: "行情咨询",
    INTENT_AFTER_SALES: "售后客诉",
    INTENT_KNOWLEDGE: "业务咨询",
    INTENT_GREETING: "打招呼",
    INTENT_FALLBACK: "未识别",
}


@dataclass
class NLUResult:
    intent: str = INTENT_FALLBACK
    category: Optional[str] = None
    category_name: Optional[str] = None
    weight_kg: Optional[float] = None
    address: Optional[str] = None
    lat: float = 0.0
    lng: float = 0.0
    pickup_window: Optional[str] = None
    settlement_mode: Optional[str] = None
    issue: Optional[str] = None           # 售后问题类型
    raw_text: str = ""

    @property
    def intent_name(self) -> str:
        return INTENT_NAMES.get(self.intent, self.intent)


# ---------------- 意图分类 ----------------
_GREETING_KW = ("你好", "您好", "hi", "hello", "在吗", "哈喽")
_INQUIRY_KW = ("价格", "报价", "多少钱", "行情", "单价", "收费", "怎么收钱", "值钱")
_AFTERSALES_KW = ("投诉", "争议", "重量不对", "缺斤", "短斤", "漏收", "错收", "发票",
                  "没到账", "没收到钱", "纠纷", "补偿", "退款", "少算", "少了", "称重")
_KNOWLEDGE_KW = ("合规", "规定", "要求", "条件", "周期", "登记", "材料", "资质",
                 "怎么合作", "流程", "需要什么")
_CREATE_KW = ("收废", "回收", "卖", "出售", "处理", "清运", "拉走", "上门收", "上门")


def classify_intent(text: str) -> str:
    # 业务意图优先（避免"你好，我想卖废铜"被当成打招呼）
    if any(k in text for k in _INQUIRY_KW):
        return INTENT_ORDER_INQUIRY
    if any(k in text for k in _AFTERSALES_KW):
        return INTENT_AFTER_SALES
    if any(k in text for k in _KNOWLEDGE_KW):
        return INTENT_KNOWLEDGE
    if any(k in text for k in _CREATE_KW):
        return INTENT_ORDER_CREATE
    if any(k in text for k in _GREETING_KW):
        return INTENT_GREETING
    return INTENT_FALLBACK


# ---------------- 实体抽取 ----------------
def extract_category(text: str):
    """按别名最长优先匹配废料品类，返回 (code, name)。"""
    best = None
    for cat in CATEGORIES:
        for alias in cat.aliases:
            if alias in text and (best is None or len(alias) > best[1]):
                best = (cat, len(alias))
    if best is None:
        return None, None
    return best[0].code, best[0].name


_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000}


def cn2num(s: str) -> Optional[float]:
    total, num = 0, 0
    for ch in s:
        if ch in _CN_DIGITS:
            num = _CN_DIGITS[ch]
        elif ch in _CN_UNITS:
            u = _CN_UNITS[ch]
            if num == 0:
                num = 1
            if ch == "万":
                total = (total + num) * u
                num = 0
            else:
                total += num * u
                num = 0
        else:
            return None
    return float(total + num)


_WEIGHT_ARABIC = [
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:吨|t|T)(?![0-9a-zA-Z])"), 1000.0),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:公斤|千克|kg|KG)(?![0-9a-zA-Z])"), 1.0),
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:斤)(?![0-9a-zA-Z])"), 0.5),
]
_WEIGHT_CN = re.compile(r"([零一二两三四五六七八九十百千万]+)\s*(吨|公斤|千克|斤)")


def extract_weight(text: str) -> Optional[float]:
    for pat, mult in _WEIGHT_ARABIC:
        m = pat.search(text)
        if m:
            return round(float(m.group(1)) * mult, 1)
    m = _WEIGHT_CN.search(text)
    if m:
        num = cn2num(m.group(1))
        if num is not None:
            unit = m.group(2)
            mult = 1000.0 if unit == "吨" else (1.0 if unit in ("公斤", "千克") else 0.5)
            return round(num * mult, 1)
    return None


_ADDR_MARKERS = ("路", "街", "号", "区", "园区", "仓库", "厂", "大厦", "栋", "楼", "巷")
_ADDR_PREFIX = re.compile(r"^(?:地址是|地址在|地址|位于|在|送到|拉到|我在|公司)?(.*)$")


def extract_address(text: str) -> Optional[str]:
    segments = re.split(r"[，。,；;！!？?\s]+", text)
    for seg in segments:
        if len(seg) >= 2 and any(m in seg for m in _ADDR_MARKERS):
            return _ADDR_PREFIX.sub(r"\1", seg)
    return None


def mock_geocode(address: str):
    """地址 -> 模拟经纬度（确定性哈希，仅演示用）。"""
    h = zlib.crc32(address.encode("utf-8"))
    lat = BASE_LOCATION[0] + (h % 1000) / 100000.0
    lng = BASE_LOCATION[1] + ((h // 1000) % 1000) / 100000.0
    return round(lat, 6), round(lng, 6)


_TIME_KW = (
    ("今天下午", ("今天下午",)),
    ("今天上午", ("今天上午",)),
    ("今天", ("今天", "今晚", "现在")),
    ("明天", ("明天", "明早", "明天上午", "明天下午")),
    ("后天", ("后天",)),
    ("本周内", ("本周", "这几天")),
    ("尽快", ("尽快", "马上", "立刻", "越快越好", "随时")),
)


def extract_time(text: str) -> Optional[str]:
    for label, kws in _TIME_KW:
        if any(k in text for k in kws):
            return label
    m = re.search(r"(上午|下午|晚上|中午)\s*(\d{1,2})?\s*[点时]", text)
    if m:
        return f"今天{m.group(1)}" + (f"{m.group(2)}点" if m.group(2) else "")
    return None


def extract_settlement(text: str) -> Optional[str]:
    if "周结" in text:
        return "周结"
    if "月结" in text or "每月" in text:
        return "月结"
    return None


_ISSUE_RULES = (
    ("重量争议", ("重量", "缺斤", "短斤", "少了", "称重", "少算")),
    ("漏收错收", ("漏收", "错收", "没收", "少收", "没来收")),
    ("货款结算", ("没收到钱", "没到账", "货款", "打款", "对账", "结款")),
    ("发票问题", ("发票", "开票", "专票", "普票")),
    ("合同纠纷", ("合同", "违约", "纠纷", "协议")),
    ("服务投诉", ("投诉", "态度", "服务差", "司机")),
)


def extract_issue(text: str) -> Optional[str]:
    for name, kws in _ISSUE_RULES:
        if any(k in text for k in kws):
            return name
    return None


# ---------------- 主入口 ----------------
_ALLOWED_ISSUES = ("重量争议", "漏收错收", "货款结算", "发票问题", "合同纠纷", "服务投诉")


def _from_llm(text: str, data: dict) -> NLUResult:
    """将 LLM 返回的 JSON 校验并转换为 NLUResult（字段不合法则留空）。"""
    r = NLUResult(raw_text=text)
    intent = str(data.get("intent") or "").strip().upper()
    r.intent = intent if intent in _LLM_INTENTS else INTENT_FALLBACK

    code = str(data.get("category_code") or "").strip().upper()
    if code in CATEGORY_BY_CODE:
        r.category = code
        r.category_name = CATEGORY_BY_CODE[code].name
    elif data.get("category_name"):
        r.category_name = str(data["category_name"])

    try:
        wv = float(data.get("weight_kg"))
        if wv > 0:
            r.weight_kg = round(wv, 1)
    except (TypeError, ValueError):
        pass

    addr = data.get("address")
    if isinstance(addr, str) and len(addr.strip()) >= 2:
        r.address = addr.strip()
        r.lat, r.lng = mock_geocode(r.address)

    pw = data.get("pickup_window")
    if isinstance(pw, str) and pw.strip():
        r.pickup_window = pw.strip()
    sm = data.get("settlement_mode")
    if sm in ("周结", "月结"):
        r.settlement_mode = sm
    issue = data.get("issue")
    if r.intent == INTENT_AFTER_SALES and issue in _ALLOWED_ISSUES:
        r.issue = issue
    return r


def parse(text: str, llm=None) -> NLUResult:
    """一次完整解析：优先 LLM（若可用且成功），否则回退规则引擎。

    :param text: 客户消息
    :param llm: 可选 LLMIntentionEngine 实例（available 时启用）
    """
    text = (text or "").strip()
    if llm is not None and getattr(llm, "available", False):
        data = llm.parse(text)
        if data:
            return _from_llm(text, data)
    return _rule_parse(text)


def _rule_parse(text: str) -> NLUResult:
    result = NLUResult(raw_text=text)
    result.intent = classify_intent(text)

    code, name = extract_category(text)
    result.category, result.category_name = code, name
    result.weight_kg = extract_weight(text)
    result.address = extract_address(text)
    if result.address:
        result.lat, result.lng = mock_geocode(result.address)
    result.pickup_window = extract_time(text)
    result.settlement_mode = extract_settlement(text)
    if result.intent == INTENT_AFTER_SALES:
        result.issue = extract_issue(text)
    return result


_LLM_INTENTS = {INTENT_ORDER_CREATE, INTENT_ORDER_INQUIRY, INTENT_AFTER_SALES,
                INTENT_KNOWLEDGE, INTENT_GREETING, INTENT_FALLBACK}
