# -*- coding: utf-8 -*-
"""全局配置：品类字典、车队、SLA 矩阵、模拟坐标等。"""
from __future__ import annotations

import os
from pathlib import Path

from .models import Vehicle, WasteCategory

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = Path(os.environ.get("RECYCLE_DB_PATH", str(DATA_DIR / "recycle.db")))

# 废料品类字典（吨单价仅用于演示）
CATEGORIES: list = [
    WasteCategory("CU", "废铜", ["废铜", "紫铜", "黄铜", "铜线", "铜"], 48000.0),
    WasteCategory("AL", "废铝", ["废铝", "铝线", "铝合金", "铝"], 12500.0),
    WasteCategory("STEEL", "废钢", ["废钢", "废铁", "钢材", "铁"], 2350.0),
    WasteCategory("STAINLESS", "不锈钢", ["不锈钢"], 7200.0),
    WasteCategory("PAPER", "废纸", ["废纸", "纸板", "纸箱", "书本", "报纸"], 1250.0),
    WasteCategory("PLASTIC", "废塑料", ["废塑料", "塑料瓶", "塑料"], 2600.0),
    WasteCategory("GLASS", "废玻璃", ["废玻璃", "玻璃"], 420.0),
    WasteCategory("ELECTRONIC", "电子废料", ["电子垃圾", "线路板", "废旧家电", "电脑"], 6800.0),
    WasteCategory("BATTERY", "废电池", ["废电池", "电瓶", "锂电池"], -500.0, hazardous=True),
    WasteCategory("OIL", "废机油", ["废机油", "废油", "机油"], -800.0, hazardous=True),
]

CATEGORY_BY_CODE = {c.code: c for c in CATEGORIES}

# 车队（模拟）
VEHICLES: list = [
    Vehicle("沪A·8K231", 3000.0, 0.0, 31.2304, 121.4737),
    Vehicle("沪B·5M018", 5000.0, 1200.0, 31.2401, 121.4902),
    Vehicle("沪C·2T905", 8000.0, 0.0, 31.2206, 121.4553),
    Vehicle("沪D·7Q112", 2000.0, 0.0, 31.2359, 121.5008),
    Vehicle("沪E·9W336", 5000.0, 0.0, 31.2145, 121.4412),
]

# 售后 SLA 分级矩阵（响应时效 / 处置时限 / 升级对象）
SLA_MATRIX = {
    "常规": {"response_hours": 24, "deadline_days": 5, "escalate_to": "售后主管"},
    "紧急": {"response_hours": 12, "deadline_days": 3, "escalate_to": "售后小组 + 质检主管"},
    "复杂": {"response_hours": 12, "deadline_days": 10, "escalate_to": "高管层 + 专项小组"},
}

SETTLEMENT_MODES = ("周结", "月结")

# 模拟坐标基准（上海）与平均车速（ETA 估算用）
BASE_LOCATION = (31.2304, 121.4737)
AVG_SPEED_KMH = 28.0

# 演示默认上门窗口
DEFAULT_PICKUP = "尽快（24 小时内）"

# C 端回收机 IoT 终端（社区场景）
MACHINES = [
    {"machine_id": "RM-001", "location": "阳光花园社区东门", "status": "ONLINE"},
    {"machine_id": "RM-002", "location": "幸福里小区快递柜旁", "status": "ONLINE"},
    {"machine_id": "RM-003", "location": "云锦苑社区服务中心", "status": "MAINTENANCE"},
]

# 回收机支持类别（元/kg 的 C 端单价）
MACHINE_CATEGORIES = {
    "PAPER": {"name": "废纸", "price_per_kg": 0.8},
    "PLASTIC": {"name": "塑料瓶", "price_per_kg": 1.2},
    "GLASS": {"name": "玻璃瓶", "price_per_kg": 0.15},
    "METAL": {"name": "金属罐", "price_per_kg": 7.0},
    "TEXTILE": {"name": "旧衣物", "price_per_kg": 0.6},
}

# 知识库 FAQ（售后自动拦截用）
KNOWLEDGE_BASE = {
    "合规要求": "根据《再生资源回收管理办法》，生产性废旧金属回收需实名登记并留存交易台账，"
                "危险废物处置需具备相应资质并生成转移联单。",
    "实名登记": "首次合作需提供营业执照/身份证件完成公安备案登记，实名信息加密存储。",
    "结算周期": "支持周结与月结：周结每周一对账打款，月结每月 1 日对账、5 日前打款；"
                "长期合作可申请包年协议与专属结算方案。",
    "回收品类": "主营：废铜、废铝、废钢、不锈钢、废纸、废塑料、废玻璃、电子废料；"
                "危险废物（废电池、废机油）按环保要求专项处置。",
    "价格行情": "价格随行就市，以当日系统报价为准；大批量可申请议价。",
    "危险废物": "危险废物需单独申报、专车转运，并生成危险废物转移联单，全程可溯源。",
    "开发票": "支持开具增值税专用发票/普通发票，结算后自动推送电子发票。",
    "回收机使用": "社区回收机支持扫码-投递-自动称重-收益秒到账，全程无人化自助；"
                  "投放前请按提示分类，金属罐、纸类、塑料瓶、旧衣物均可回收。",
}
