# -*- coding: utf-8 -*-
"""智能派单引擎（对应设计方案第二章：智能派单算法）。

综合考虑车辆载重、实时位置、高峰时段，输出最优清运车辆与 ETA。
无可用车辆时返回 None，由上层触发人工调度升级。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional

from .config import AVG_SPEED_KMH
from .models import Vehicle


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _peak_factor(pickup_window: Optional[str], hour: Optional[int] = None) -> float:
    if pickup_window and any(k in pickup_window for k in ("下午", "晚上", "晚高峰")):
        return 1.25
    if hour is not None and (17 <= hour <= 19 or 8 <= hour <= 9):
        return 1.2
    return 1.0


@dataclass
class DispatchPlan:
    vehicle: Vehicle
    distance_km: float
    eta_minutes: int
    reason: str


def plan_dispatch(vehicles: List[Vehicle], weight_kg: float,
                  lat: float, lng: float,
                  pickup_window: Optional[str] = None,
                  hour: Optional[int] = None) -> Optional[DispatchPlan]:
    """返回最优派单方案；无可用运力返回 None。"""
    candidates = [v for v in vehicles if v.available and v.free_capacity >= weight_kg]
    if not candidates:
        return None

    best: Optional[DispatchPlan] = None
    best_score: Optional[float] = None
    peak = _peak_factor(pickup_window, hour)
    for v in candidates:
        dist = haversine_km(v.lat, v.lng, lat, lng)
        util = v.current_load_kg / max(v.capacity_kg, 1.0) if v.capacity_kg else 0.0
        # 综合评分：距离(含高峰系数) 60% + 装载率惩罚 40%，越小越优
        score = dist * peak * 0.6 + util * dist * 0.4
        if best_score is None or score < best_score:
            eta = max(15, int(dist / AVG_SPEED_KMH * 60) + 20)
            reason = (f"载重余量 {v.free_capacity:,.0f}kg >= 订单 {weight_kg:,.0f}kg，"
                      f"距离 {dist:.1f}km")
            best = DispatchPlan(v, dist, eta, reason)
            best_score = score
    return best
