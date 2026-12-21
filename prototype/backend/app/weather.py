"""Weather provider. MOCK_MODE=1 reads fixtures; otherwise QWeather via httpx."""
import httpx

from . import config
from .mock_data import envelope, load_fixture


def get_current_weather() -> dict:
    if config.MOCK_MODE:
        return envelope("mock", load_fixture("weather"))

    resp = httpx.get(
        "https://api.qweather.com/v7/weather/now",
        params={"key": config.QWEATHER_KEY, "location": config.MIRROR_LOCATION},
        timeout=10,
    )
    resp.raise_for_status()
    now = resp.json()["now"]
    data = {
        "temp": float(now.get("temp", 0)),
        "desc": now.get("text", ""),
        "humidity": float(now.get("humidity", 0)),
        "windSpeed": float(now.get("windSpeed", 0)),
        "rainProb": 0.0,
        "ts": resp.json().get("updateTime", ""),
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

    resp = httpx.get(
        "https://api.qweather.com/v7/weather/3d",
        params={"key": config.QWEATHER_KEY, "location": config.MIRROR_LOCATION},
        timeout=10,
    )
    resp.raise_for_status()
    days = [
        {
            "date": d.get("date", ""),
            "tempMax": float(d.get("tempMax", 0)),
            "tempMin": float(d.get("tempMin", 0)),
            "desc": d.get("textDay", ""),
        }
        for d in resp.json().get("daily", [])
    ]
    return envelope("qweather", {"days": days})
