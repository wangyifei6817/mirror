"""Runtime configuration. All knobs are environment variables so the same
code runs on the Mac prototype and on the Pi 5 with real API keys.
"""
import os

MOCK_MODE = os.getenv("MOCK_MODE", "1") == "1"
QWEATHER_KEY = os.getenv("QWEATHER_KEY", "")
LLM_KEY = os.getenv("LLM_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
MIRROR_LOCATION = os.getenv("MIRROR_LOCATION", "31.23,121.47")
PIPER_VOICE = os.getenv("PIPER_VOICE", "")

MQTT_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))

FIXTURES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures")
