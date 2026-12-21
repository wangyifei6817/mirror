"""FastAPI entry point for the software-only mirror prototype."""
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask

from . import config, llm, mock_data, weather
from .mqtt_client import T_CHAT_RESP, bridge
from .outfit import decide_outfit

AUDIO_DIR = Path(__file__).resolve().parent / "tmp"
AUDIO_DIR.mkdir(exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    bridge.connect()
    yield
    bridge.stop()


app = FastAPI(title="Mirror Prototype", lifespan=lifespan)


class ChatIn(BaseModel):
    text: str
    request_id: str = ""


class ChatOut(BaseModel):
    text: str
    request_id: str
    ts: str


class SynthIn(BaseModel):
    text: str
    engine: str = "piper"


def _outfit_envelope() -> dict:
    current = weather.get_current_weather()
    return mock_data.envelope(current["source"], decide_outfit(current["data"]))


@app.get("/api/state")
def api_state():
    """Full snapshot for the MagicMirror helper polling fallback."""
    current = weather.get_current_weather()
    return {
        "schema_version": 1,
        "ts": mock_data.now_iso(),
        "source": "mock" if config.MOCK_MODE else "live",
        "weather": current,
        "forecast": weather.get_forecast(),
        "outfit": mock_data.envelope(current["source"], decide_outfit(current["data"])),
        "chat": {"pairs": mock_data.load_fixture("chat").get("pairs", [])},
        "agent": {
            "state": "mock" if config.MOCK_MODE else "ok",
            "offline": bool(config.MOCK_MODE),
        },
    }


@app.post("/api/chat")
def api_chat(body: ChatIn) -> ChatOut:
    current = weather.get_current_weather()["data"]
    answer = llm.reply(body.text, current, body.request_id)
    result = ChatOut(
        text=answer, request_id=body.request_id, ts=mock_data.now_iso()
    )
    bridge.publish(T_CHAT_RESP, result.model_dump())
    return result


@app.get("/api/weather")
def api_weather():
    return weather.get_current_weather()


@app.get("/api/outfit")
def api_outfit():
    return _outfit_envelope()


@app.post("/api/voice/transcribe")
async def api_transcribe(file: UploadFile = File(...)):
    from .voice.stt import transcribe

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp.write(await file.read())
        path = tmp.name
    try:
        text = transcribe(path)
    finally:
        os.unlink(path)
    return {"text": text, "ts": mock_data.now_iso()}


@app.post("/api/voice/synthesize")
def api_synthesize(body: SynthIn):
    from .voice.tts import synthesize

    fd, out_path = tempfile.mkstemp(suffix=".wav", dir=AUDIO_DIR)
    os.close(fd)
    synthesize(body.text, out_path, engine=body.engine)
    return FileResponse(
        out_path,
        media_type="audio/wav",
        filename="speech.wav",
        background=BackgroundTask(os.unlink, out_path),
    )


@app.get("/api/voice/wake/status")
def api_wake_status():
    return {"state": bridge.wake_state, "offline": bool(config.MOCK_MODE)}
