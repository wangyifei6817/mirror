"""Chat reply provider. MOCK_MODE=1 uses fixtures; otherwise an OpenAI-compatible API."""
import json

import httpx

from . import config
from .mock_data import mock_reply


def reply(text: str, weather: dict | None = None, request_id: str = "") -> str:
    if config.MOCK_MODE:
        return mock_reply(text, weather, request_id)

    try:
        resp = httpx.post(
            f"{config.LLM_BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {config.LLM_KEY}"},
            json={
                "model": config.LLM_MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": "你是智能镜助手。用中文简洁回答；涉及天气时参考提供的天气数据。",
                    },
                    {
                        "role": "user",
                        "content": f"天气数据：{json.dumps(weather or {}, ensure_ascii=False)}\n用户：{text}",
                    },
                ],
            },
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        # Real API unavailable: keep the prototype usable, labeled as offline.
        return mock_reply(text, weather, request_id) + "（实时服务不可用，已回退离线模式）"
