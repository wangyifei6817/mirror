"""Fixture loader and offline reply templates.

All MQTT payloads share one envelope so the UI can label offline data.
"""
import json
import os
from datetime import datetime

from .config import FIXTURES_DIR


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def envelope(source: str, data: dict) -> dict:
    return {
        "schema_version": 1,
        "ts": now_iso(),
        "source": source,
        "data": data,
    }


def load_fixture(name: str):
    path = os.path.join(FIXTURES_DIR, f"{name}.json")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


WEATHER_INTENTS = ("天气", "气温", "温度", "下雨", "湿度", " forecast", "预报")
OUTFIT_INTENTS = ("穿", "穿搭", "衣服", "外套", "着装")
CHITCHAT_POOL = (
    "我在这里，随时可以问我天气或穿搭。",
    "离线演示模式运行正常，有什么想聊的？",
    "你好呀，今天想了解天气还是穿搭？",
)


def mock_reply(text: str, weather: dict | None = None, request_id: str = "") -> str:
    """Deterministic offline reply. `request_id` picks a stable chitchat line."""
    text = (text or "").strip()
    weather = weather or load_fixture("weather")

    if any(k in text for k in OUTFIT_INTENTS):
        # Lazy import avoids a module-level cycle with outfit.py.
        from .outfit import decide_outfit

        return decide_outfit(weather)["advice"]

    if any(k in text for k in WEATHER_INTENTS):
        return (
            f"现在{weather.get('desc', '未知')}，气温 {weather.get('temp', '--')}°C，"
            f"湿度 {weather.get('humidity', '--')}%，降雨概率 "
            f"{float(weather.get('rainProb', 0)) * 100:.0f}%。"
        )

    pairs = load_fixture("chat").get("pairs", [])
    for pair in pairs:
        if pair["q"] in text or (text in pair["q"] and len(text) >= 2):
            return pair["a"]

    if any(k in text for k in ("你好", "hello", "hi", "在吗", "嗨")):
        idx = sum(ord(c) for c in (request_id or text)) % len(CHITCHAT_POOL)
        return CHITCHAT_POOL[idx]

    return "我目前处于离线演示模式，可以问我天气或穿搭"
