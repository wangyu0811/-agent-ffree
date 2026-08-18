# -*- coding: utf-8 -*-
"""LLM 意图识别引擎（OpenAI 兼容接口，如 DeepSeek / OpenAI / Ollama）。

配置（环境变量）：
    RECYCLE_LLM_BASE_URL   默认 https://api.deepseek.com/v1
    RECYCLE_LLM_API_KEY    必填；未配置时 available=False，上层自动回退规则引擎
    RECYCLE_LLM_MODEL      默认 deepseek-chat
    RECYCLE_LLM_TIMEOUT    默认 20 秒

调用失败（网络/超时/格式错误）时 parse() 返回 None，上层回退规则 NLU，
保证系统在无外部依赖时依然可用。
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Optional

DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"

SYSTEM_PROMPT = """你是资源回收业务系统的意图识别引擎。
请将客户消息解析为严格 JSON（只输出 JSON，不要输出任何其他文字），字段如下：
{
  "intent": "ORDER_CREATE | ORDER_INQUIRY | AFTER_SALES | KNOWLEDGE | GREETING | FALLBACK",
  "category_code": "废料品类代码：CU/AL/STEEL/STAINLESS/PAPER/PLASTIC/GLASS/ELECTRONIC/BATTERY/OIL，无则 null",
  "category_name": "品类中文名（如 废铜），无则 null",
  "weight_kg": "预估重量，统一换算为公斤的数值，如 3吨->3000，无则 null",
  "address": "上门回收地址（去掉“地址是/在”等前缀），无则 null",
  "pickup_window": "上门时间窗口（如 今天下午/明天上午），无则 null",
  "settlement_mode": "结算方式：周结/月结，无则 null",
  "issue": "售后问题类型：重量争议/漏收错收/货款结算/发票问题/合同纠纷/服务投诉，非售后场景为 null"
}"""

_VALID_INTENTS = {"ORDER_CREATE", "ORDER_INQUIRY", "AFTER_SALES",
                  "KNOWLEDGE", "GREETING", "FALLBACK"}


class LLMIntentionEngine:
    def __init__(self, base_url: Optional[str] = None,
                 api_key: Optional[str] = None,
                 model: Optional[str] = None,
                 timeout: float = 20.0,
                 http_open=None):
        # 配置优先级：构造函数参数 > 环境变量 > 项目根目录 llm_config.json
        file_cfg = self._load_config_file()
        self.api_key = (api_key or os.environ.get("RECYCLE_LLM_API_KEY")
                        or (file_cfg or {}).get("api_key") or "")
        self.base_url = (base_url or os.environ.get("RECYCLE_LLM_BASE_URL")
                         or (file_cfg or {}).get("base_url")
                         or DEFAULT_BASE_URL).rstrip("/")
        self.model = (model or os.environ.get("RECYCLE_LLM_MODEL")
                      or (file_cfg or {}).get("model") or DEFAULT_MODEL)
        self.timeout = timeout
        self._http_open = http_open  # 测试注入

    @staticmethod
    def _load_config_file() -> Optional[dict]:
        """读取项目根目录的 llm_config.json（可选，便于免命令配置）。"""
        p = Path(__file__).resolve().parent.parent / "llm_config.json"
        try:
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
        except Exception:  # noqa: BLE001 - 配置损坏时按未配置处理
            return {}
        return {}

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def parse(self, text: str) -> Optional[dict]:
        """调用 LLM 返回结构化 JSON；未配置或失败返回 None。"""
        if not self.available:
            return None
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
            "temperature": 0.0,
            "stream": False,
        }
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        try:
            opener = self._http_open or urllib.request.urlopen
            with opener(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            content = body["choices"][0]["message"]["content"]
            return self._extract_json(content)
        except Exception:  # noqa: BLE001 - 任何失败都回退规则引擎
            return None

    @staticmethod
    def _extract_json(content: str) -> Optional[dict]:
        content = (content or "").strip()
        m = re.search(r"```(?:json)?\s*(.*?)```", content, re.S)
        if m:
            content = m.group(1).strip()
        start, end = content.find("{"), content.rfind("}")
        if start == -1 or end == -1:
            return None
        try:
            data = json.loads(content[start:end + 1])
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None
