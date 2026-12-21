"""End-to-end smoke test for the software-only mirror prototype.

Run with the backend already started:
  ./prototype/backend/.venv/bin/python prototype/scripts/smoke_test.py
"""
import json
import sys
import tempfile
import time
import wave
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np
import paho.mqtt.client as mqtt
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from app.mock_data import load_fixture, now_iso  # noqa: E402
from app.outfit import decide_outfit  # noqa: E402
from app.voice.stt import transcribe  # noqa: E402
from app.voice.tts import synthesize  # noqa: E402
from app.voice.wake import DEFAULT_THRESHOLD, TtsPlayer, WakeListener, run_pipeline_from_wav  # noqa: E402

API = "http://127.0.0.1:8000"
BROKER = ("127.0.0.1", 1883)
CHINESE_MODEL = str(ROOT / "wakeword" / "models" / "xiaojing.onnx")
THRESHOLD = DEFAULT_THRESHOLD
LOG_PATH = ROOT / "wakeword" / "recall.log"

_tmp_dir = tempfile.TemporaryDirectory(prefix="mirror-smoke-")
TMP = Path(_tmp_dir.name)


def log(stage: str, detail: str = "") -> None:
    ts = datetime.now().astimezone().isoformat(timespec="milliseconds")
    line = f"[{ts}] {stage} {detail}".rstrip()
    print(line, flush=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


class Collector:
    def __init__(self):
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=f"smoke-test-{now_iso()}"
        )
        self.messages: list[tuple[str, dict, str]] = []
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        client.subscribe("mirror/home/#")

    def _on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return
        ts = datetime.now().astimezone().isoformat(timespec="milliseconds")
        self.messages.append((msg.topic, payload, ts))

    def start(self):
        self.client.connect(*BROKER, 60)
        self.client.loop_start()
        time.sleep(0.5)

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()

    def wait_for(self, topic: str, timeout: float = 12, predicate=None):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for item in self.messages:
                if item[0] == topic and (predicate is None or predicate(item[1])):
                    return item
            time.sleep(0.1)
        raise AssertionError(f"no matching message received on {topic}")


def make_command_wav(phrase: str) -> str:
    synth = TMP / "smoke_synth.wav"
    synthesize(phrase, str(synth), engine="piper")
    with wave.open(str(synth), "rb") as wf:
        sr = wf.getframerate()
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    if sr != 16000:
        pcm = np.clip(
            resample_poly(pcm.astype(np.float64), 16000, sr), -32768, 32767
        ).astype(np.int16)
    out = TMP / "smoke_command_16k.wav"
    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(pcm.tobytes())
    return str(out)


def check_http() -> None:
    r = httpx.get(f"{API}/api/state", timeout=10)
    r.raise_for_status()
    state = r.json()
    assert state["source"] == "mock", state
    assert state["weather"]["schema_version"] == 1
    assert state["weather"]["source"] == "mock"
    assert state["outfit"]["data"]["advice"]
    log("HTTP state OK", f"source={state['source']}")

    outfit_weather = decide_outfit(load_fixture("weather"))
    expected = next(
        pair["a"] for pair in load_fixture("chat")["pairs"] if pair["q"] == "今天穿什么"
    )
    r = httpx.post(
        f"{API}/api/chat",
        json={"text": "今天穿什么", "request_id": "smoke-1"},
        timeout=10,
    )
    r.raise_for_status()
    assert r.json()["text"] == expected, r.json()
    log("HTTP chat OK", r.json()["text"])
    return expected, outfit_weather


def check_outfit_rules(outfit_weather: dict) -> None:
    result = decide_outfit({"temp": 5, "rainProb": 0.8, "windSpeed": 7})
    assert "羽绒服" in result["items"] and "带伞" in result["items"], result
    assert decide_outfit({"temp": 30, "rainProb": 0, "windSpeed": 1})["items"] == ["短袖"]
    assert set(result.keys()) == set(outfit_weather.keys()), "fixture shape drift"
    log("Outfit rules OK", ",".join(result["items"]))


def check_mqtt(collector: Collector, expected_reply: str) -> None:
    for topic in ("mirror/home/weather/current", "mirror/home/outfit/advice"):
        item = collector.wait_for(topic)
        payload = item[1]
        assert payload.get("schema_version") == 1 and payload.get("ts"), payload
        assert payload.get("source") == "mock", payload
        log("retained OK", topic)

    status = collector.wait_for("mirror/home/agent/status")[1]
    assert status.get("state") == "mock" and status.get("offline") is True, status
    log("retained OK", "mirror/home/agent/status")

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id=f"smoke-pub-{now_iso()}"
    )
    client.connect(*BROKER, 60)
    client.loop_start()
    client.publish(
        "mirror/home/chat/request",
        json.dumps({"text": "今天穿什么", "request_id": "smoke-2"}),
    )
    response = collector.wait_for(
        "mirror/home/chat/response",
        predicate=lambda p: p.get("request_id") == "smoke-2",
    )
    assert response[1]["text"] == expected_reply, response
    log("MQTT chat matches HTTP path", response[1]["text"])
    client.loop_stop()
    client.disconnect()


def check_stt_tts() -> str:
    wav_path = make_command_wav("今天天气不错")
    text = transcribe(wav_path)
    assert "天气" in text, text
    log("STT OK", text)

    out = TMP / "smoke_tts.wav"
    synthesize("今天天气不错，适合出门。", str(out))
    assert out.stat().st_size > 1000
    with wave.open(str(out), "rb") as wf:
        duration = wf.getnframes() / wf.getframerate()
    assert duration > 1.0, duration
    log("TTS OK", f"duration={duration:.2f}s")
    return wav_path


def check_wake_model() -> None:
    listener = WakeListener(model_path=CHINESE_MODEL, threshold=THRESHOLD)
    scores = [
        listener.detect_file(str(ROOT / "wakeword" / "positive" / f"xiaojing_{i:03d}.wav"))
        for i in range(10)
    ]
    hits = sum(s >= THRESHOLD for s in scores)
    assert hits >= 7, f"recall {hits}/10, scores={scores}"
    log("Wake model OK", f"recall={hits}/10 threshold={THRESHOLD} min={min(scores):.3f}")
    return listener


def check_pipeline(collector: Collector, command_wav: str, listener: WakeListener) -> None:
    """Drive a real detection first, then the full wake→STT→chat→TTS→idle chain."""
    player = TtsPlayer()
    player.start()

    score = listener.detect_file(str(ROOT / "wakeword" / "positive" / "xiaojing_000.wav"))
    assert score >= THRESHOLD, f"wake sample did not trigger: {score}"
    log("PIPELINE WAKE", f"score={score:.3f}")

    start = len(collector.messages)
    text = run_pipeline_from_wav(command_wav, score=score)
    assert "天气" in text, text

    wake = transcript = response = idle = None
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        new = collector.messages[start:]
        wake = next(
            (m for m in new if m[0] == "mirror/home/voice/wake" and m[1]["state"] == "wake"),
            None,
        )
        transcript = next((m for m in new if m[0] == "mirror/home/voice/transcript"), None)
        response = next((m for m in new if m[0] == "mirror/home/chat/response"), None)
        idle = next(
            (m for m in new if m[0] == "mirror/home/voice/wake" and m[1]["state"] == "idle"),
            None,
        )
        if all((wake, transcript, response, idle)):
            break
        time.sleep(0.1)

    assert wake and transcript and response and idle, "pipeline messages incomplete"
    assert wake[2] <= transcript[2] <= response[2] <= idle[2], "pipeline ordering wrong"
    log("PIPELINE STT", f"{transcript[1]['text']} ts={transcript[2]}")
    log("PIPELINE CHAT", f"{response[1]['text']} ts={response[2]}")
    time.sleep(3)  # allow the TTS player to synthesize and play the reply
    player.stop()
    assert player.played, "TTS playback did not complete"
    log("PIPELINE IDLE", f"ts={idle[2]}")
    log("PIPELINE TTS", "Piper playback completed")
    log("PIPELINE DONE", "wake -> transcribe -> chat -> TTS -> idle")


def main() -> None:
    log("SMOKE START")
    collector = Collector()
    collector.start()
    try:
        expected, outfit_weather = check_http()
        check_outfit_rules(outfit_weather)
        check_mqtt(collector, expected)
        command_wav = check_stt_tts()
        listener = check_wake_model()
        check_pipeline(collector, command_wav, listener)
    finally:
        collector.stop()
        _tmp_dir.cleanup()
    log("SMOKE PASS")


if __name__ == "__main__":
    main()
