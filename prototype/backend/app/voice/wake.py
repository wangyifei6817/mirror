"""Wake-word detection and the wake -> STT -> chat -> TTS pipeline.

Audio I/O uses sounddevice (bundled PortAudio); no PyAudio needed.
"""
import argparse
import json
import os
import tempfile
import threading
import time
import uuid
import wave
from pathlib import Path

import numpy as np
import paho.mqtt.client as mqtt
import sounddevice as sd

from .. import config
from ..mock_data import now_iso
from ..mqtt_client import (
    T_CHAT_REQ,
    T_CHAT_RESP,
    MqttBridge,
)
from .stt import transcribe
from .tts import synthesize

SAMPLE_RATE = 16000
FRAME_SIZE = 1280  # 80 ms at 16 kHz, the frame size openWakeWord expects
SILENCE_SEC = 0.8
ENERGY_THRESHOLD = 300.0  # int16 RMS below this counts as silence
DEFAULT_THRESHOLD = 0.45  # tuned for the Chinese "小镜小镜" model

# Publish-only: the FastAPI bridge owns chat/request subscriptions and replies.
voice_bridge = MqttBridge(
    client_id=f"mirror-voice-{os.getpid()}", inbound=False
)


def ensure_bridge() -> None:
    """Connect the voice process's publish-only bridge when running standalone."""
    if voice_bridge.connected:
        return
    voice_bridge.connect()
    deadline = time.monotonic() + 3
    while not voice_bridge.connected and time.monotonic() < deadline:
        time.sleep(0.05)


class TtsPlayer:
    """Plays every chat/response message through the offline Piper engine."""

    def __init__(self):
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=f"mirror-tts-{os.getpid()}"
        )
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.played = False

    def start(self) -> None:
        try:
            self.client.connect_async(config.MQTT_HOST, config.MQTT_PORT, 60)
            self.client.subscribe(T_CHAT_RESP)
            self.client.loop_start()
        except Exception as exc:
            print(f"[tts] MQTT connect failed: {exc}", flush=True)

    def stop(self) -> None:
        self.client.loop_stop()
        self.client.disconnect()

    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        client.subscribe(T_CHAT_RESP)

    def _on_message(self, client, userdata, msg) -> None:
        try:
            data = json.loads(msg.payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return
        text = data.get("text", "")
        if not text:
            return
        out_path = str(Path(tempfile.gettempdir()) / "mirror_reply.wav")
        synthesize(text, out_path, engine="piper")
        with wave.open(out_path, "rb") as wf:
            frames = wf.readframes(wf.getnframes())
            rate = wf.getframerate()
        audio = np.frombuffer(frames, dtype=np.int16)
        sd.play(audio, samplerate=rate)
        sd.wait()
        self.played = True
        print(f"[tts] played: {text}", flush=True)


class WakeListener:
    def __init__(
        self,
        model_path: str | None = None,
        threshold: float = DEFAULT_THRESHOLD,
        energy_threshold: float = ENERGY_THRESHOLD,
    ):
        from openwakeword import Model

        if model_path:
            if not Path(model_path).exists():
                raise FileNotFoundError(f"wake-word model not found: {model_path}")
            models = [model_path]
        else:
            models = ["hey_jarvis"]
        self.model = Model(wakeword_models=models, inference_framework="onnx")
        self.threshold = threshold
        self.energy_threshold = energy_threshold
        self.stream = None
        self.capturing = False
        self.speech_started = False
        self.captured: list[np.ndarray] = []
        self.silence_since: float | None = None

    def start(self) -> None:
        self.stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=FRAME_SIZE,
            callback=self._audio_callback,
        )
        self.stream.start()
        print("[wake] listening on built-in microphone ...", flush=True)

    def stop(self) -> None:
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None

    def _audio_callback(self, indata, frames, time_info, status) -> None:
        pcm = indata[:, 0].copy()
        scores = self.model.predict(pcm)
        score = max(scores.values()) if scores else 0.0

        if not self.capturing and score >= self.threshold:
            self._on_wake(score)

        if not self.capturing:
            return
        self.captured.append(pcm.copy())
        rms = float(np.sqrt(np.mean(pcm.astype(np.float64) ** 2)))
        now = time.monotonic()
        if rms >= self.energy_threshold:
            self.speech_started = True
            self.silence_since = None
        elif self.speech_started:
            if self.silence_since is None:
                self.silence_since = now
            elif now - self.silence_since >= SILENCE_SEC:
                self._dispatch_capture()

    def _dispatch_capture(self) -> None:
        """Snapshot audio on the callback thread; process it off-thread."""
        pcm = (
            np.concatenate(self.captured)
            if self.captured
            else np.array([], dtype=np.int16)
        )
        self.capturing = False
        self.speech_started = False
        self.captured = []
        self.silence_since = None
        threading.Thread(target=self._process_capture, args=(pcm,), daemon=True).start()

    def _on_wake(self, score: float) -> None:
        self.capturing = True
        self.speech_started = False
        self.captured = []
        self.silence_since = None
        voice_bridge.publish_wake("wake")
        print(f"[wake] detected (score={score:.3f})", flush=True)

    def _process_capture(self, pcm: np.ndarray) -> None:
        if len(pcm) < SAMPLE_RATE // 2:
            voice_bridge.publish_wake("idle")
            return

        wav_path = str(Path(tempfile.gettempdir()) / "mirror_capture.wav")
        with wave.open(wav_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(pcm.tobytes())

        text = transcribe(wav_path)
        print(f"[stt] {text}", flush=True)
        if text:
            voice_bridge.publish_transcript(text)
            voice_bridge.publish(
                T_CHAT_REQ,
                {
                    "text": text,
                    "request_id": uuid.uuid4().hex[:8],
                    "ts": now_iso(),
                },
            )
        voice_bridge.publish_wake("idle")

    def detect_file(self, wav_path: str) -> float:
        """Return the peak wake score for a recorded wav (offline verification)."""
        with wave.open(wav_path, "rb") as wf:
            if wf.getframerate() != SAMPLE_RATE or wf.getnchannels() != 1:
                raise ValueError("wake-word wav must be 16 kHz mono")
            pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
        peak = 0.0
        for offset in range(0, len(pcm) - FRAME_SIZE + 1, FRAME_SIZE):
            scores = self.model.predict(pcm[offset : offset + FRAME_SIZE])
            peak = max(peak, max(scores.values()) if scores else 0.0)
        return peak


def run_pipeline_from_wav(wav_path: str, score: float | None = None) -> str:
    """Drive the full wake -> STT -> chat request chain from a wav file."""
    ensure_bridge()
    if score is None:
        score = DEFAULT_THRESHOLD  # caller did not supply a real detection score
    voice_bridge.publish_wake("wake")
    print(f"[wake] detected (score={score:.3f})", flush=True)
    text = transcribe(wav_path)
    print(f"[stt] {text}", flush=True)
    if text:
        voice_bridge.publish_transcript(text)
        voice_bridge.publish(
            T_CHAT_REQ,
            {"text": text, "request_id": uuid.uuid4().hex[:8], "ts": now_iso()},
        )
    voice_bridge.publish_wake("idle")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description="Mirror wake-word listener")
    parser.add_argument("--model", default=None, help="path to a custom ONNX model")
    parser.add_argument("--threshold", type=float, default=None)
    args = parser.parse_args()
    threshold = args.threshold if args.threshold is not None else DEFAULT_THRESHOLD

    ensure_bridge()
    player = TtsPlayer()
    player.start()
    listener = WakeListener(args.model, threshold)
    listener.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        listener.stop()
        player.stop()


if __name__ == "__main__":
    main()
