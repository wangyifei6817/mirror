"""MQTT bridge using paho-mqtt 2.x.

Subscriptions live in on_connect so they are restored after a reconnect.
"""
import json
import os
import threading

import paho.mqtt.client as mqtt

from . import config, llm, weather
from .mock_data import now_iso
from .outfit import outfit_envelope

PREFIX = "mirror/home"
T_WEATHER = f"{PREFIX}/weather/current"
T_FORECAST = f"{PREFIX}/weather/forecast"
T_OUTFIT = f"{PREFIX}/outfit/advice"
T_CHAT_REQ = f"{PREFIX}/chat/request"
T_CHAT_RESP = f"{PREFIX}/chat/response"
T_WAKE = f"{PREFIX}/voice/wake"
T_TRANSCRIPT = f"{PREFIX}/voice/transcript"
T_STATUS = f"{PREFIX}/agent/status"

INBOUND_TOPICS = (T_CHAT_REQ, T_TRANSCRIPT)


class MqttBridge:
    def __init__(self, client_id: str | None = None, inbound: bool = True):
        # Each process must use a unique client id or the broker kicks the other
        # session off. `inbound=False` makes a publish-only bridge for the voice CLI.
        self.inbound = inbound
        resolved_id = client_id or f"fastapi-mirror-{os.getpid()}"
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=resolved_id
        )
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(min_delay=1, max_delay=10)
        self.connected = False
        self.wake_state = "idle"

    def connect(self) -> None:
        # connect_async + loop_start lets paho retry when the broker is not up yet.
        try:
            self.client.connect_async(config.MQTT_HOST, config.MQTT_PORT, 60)
        except Exception as exc:
            print(f"[mqtt] connect failed: {exc}", flush=True)
        self.client.loop_start()

    def stop(self) -> None:
        self.client.loop_stop()
        self.client.disconnect()
        self.connected = False

    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.value != 0:
            print(f"[mqtt] connect rejected: {reason_code}", flush=True)
            return
        self.connected = True
        if self.inbound:
            for topic in INBOUND_TOPICS:
                client.subscribe(topic, qos=0)
            self.publish_retained()
        print("[mqtt] connected", flush=True)

    def _on_message(self, client, userdata, msg) -> None:
        if not self.inbound:
            return
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return

        if msg.topic == T_CHAT_REQ:
            # Never block the single paho loop thread with network I/O.
            threading.Thread(
                target=self._handle_chat, args=(payload,), daemon=True
            ).start()
        elif msg.topic == T_TRANSCRIPT:
            print(f"[mqtt] transcript: {payload.get('text', '')}", flush=True)

    def _handle_chat(self, payload: dict) -> None:
        text = payload.get("text", "")
        request_id = payload.get("request_id", "")
        current = weather.get_current_weather()["data"]
        answer = llm.reply(text, current, request_id)
        self.publish(
            T_CHAT_RESP,
            {"text": answer, "request_id": request_id, "ts": now_iso()},
        )

    def publish(self, topic: str, payload: dict, retain: bool = False) -> None:
        self.client.publish(
            topic, json.dumps(payload, ensure_ascii=False), qos=0, retain=retain
        )

    def publish_wake(self, state: str) -> None:
        self.wake_state = state
        self.publish(T_WAKE, {"state": state, "ts": now_iso()})

    def publish_transcript(self, text: str) -> None:
        self.publish(T_TRANSCRIPT, {"text": text, "ts": now_iso()})

    def publish_retained(self) -> None:
        current = weather.get_current_weather()
        self.publish(T_WEATHER, current, retain=True)
        self.publish(T_FORECAST, weather.get_forecast(), retain=True)
        self.publish(T_OUTFIT, outfit_envelope(current), retain=True)
        self.publish(
            T_STATUS,
            {
                "state": "mock" if config.MOCK_MODE else "ok",
                "offline": bool(config.MOCK_MODE),
                "ts": now_iso(),
            },
            retain=True,
        )


bridge = MqttBridge()
