"""Deterministic outfit rules shared by the HTTP and MQTT chat paths."""
from .config import FIXTURES_DIR
from .mock_data import envelope, load_fixture


def decide_outfit(weather: dict) -> dict:
    """Return {"advice", "items", "reason"} for a weather dict."""
    temp = float(weather.get("temp", 22))
    rain = float(weather.get("rainProb", 0))
    wind = float(weather.get("windSpeed", 0))

    items = []
    if temp < 10:
        items += ["羽绒服", "围巾"]
    elif temp < 20:
        items.append("外套")
    elif temp < 28:
        items.append("长袖/T恤")
    else:
        items.append("短袖")

    if rain > 0.5:
        items.append("带伞")
    if wind > 5:
        items.append("防风外套")

    advice = f"{temp:g}°C，建议" + "、".join(items) + "。"
    reason = f"气温 {temp:g}°C，降雨概率 {rain * 100:.0f}%，风速 {wind:g}m/s"
    return {"advice": advice, "items": items, "reason": reason}


def outfit_envelope(weather_envelope: dict) -> dict:
    """Build the outfit MQTT envelope from a weather envelope."""
    return envelope(weather_envelope["source"], decide_outfit(weather_envelope["data"]))


def fixture_outfit() -> dict:
    return load_fixture("outfit")
