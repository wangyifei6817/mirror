"""Weather provider. MOCK_MODE=1 reads fixtures; otherwise QWeather via httpx."""
import httpx

from . import config
from .mock_data import envelope, load_fixture


def _qweather(path: str) -> dict:
    """Fetch a QWeather payload, raising on application-level error codes."""
    resp = httpx.get(
        f"https://api.qweather.com/v7/{path}",
        params={"key": config.QWEATHER_KEY, "location": config.MIRROR_LOCATION},
        timeout=10,
    )
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("code") != "200":
        raise ValueError(f"QWeather {path} error: {payload.get('code')}")
    return payload


def get_current_weather() -> dict:
    if config.MOCK_MODE:
        return envelope("mock", load_fixture("weather"))

    try:
        now_payload = _qweather("weather/now")
        daily_payload = _qweather("weather/3d")
    except Exception as exc:
        print(f"[weather] live fetch failed, using mock: {exc}", flush=True)
        return envelope("mock", load_fixture("weather"))

    now = now_payload["now"]
    days = daily_payload.get("daily", [])
    rain_prob = float(days[0].get("prob", 0)) / 100.0 if days else 0.0
    data = {
        "temp": float(now.get("temp", 0)),
        "desc": now.get("text", ""),
        "humidity": float(now.get("humidity", 0)),
        "windSpeed": float(now.get("windSpeed", 0)),
        "rainProb": rain_prob,
        "ts": now_payload.get("updateTime", ""),
    }
    return envelope("qweather", data)


def get_forecast() -> dict:
    if config.MOCK_MODE:
        base = load_fixture("weather")
        days = [
            {"date": "2026-12-21", "tempMax": base["temp"] + 2, "tempMin": base["temp"] - 4, "desc": "多云"},
            {"date": "2026-12-22", "tempMax": base["temp"] + 1, "tempMin": base["temp"] - 5, "desc": "晴"},
            {"date": "2026-12-23", "tempMax": base["temp"] - 1, "tempMin": base["temp"] - 6, "desc": "阴"},
        ]
        return envelope("mock", {"days": days})

    try:
        payload = _qweather("weather/3d")
    except Exception as exc:
        print(f"[weather] live forecast failed: {exc}", flush=True)
        base = load_fixture("weather")
        return envelope("mock", {"days": [{"date": "", "tempMax": base["temp"], "tempMin": base["temp"], "desc": base["desc"]}]})

    days = [
        {
            "date": d.get("date", ""),
            "tempMax": float(d.get("tempMax", 0)),
            "tempMin": float(d.get("tempMin", 0)),
            "desc": d.get("textDay", ""),
        }
        for d in payload.get("daily", [])
    ]
    return envelope("qweather", {"days": days})
