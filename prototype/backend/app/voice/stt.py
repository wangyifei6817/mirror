"""Offline speech-to-text using faster-whisper (tiny, int8 CPU)."""
from faster_whisper import WhisperModel

_model = None


def get_model() -> WhisperModel:
    global _model
    if _model is None:
        _model = WhisperModel("tiny", device="cpu", compute_type="int8")
    return _model


def transcribe(wav_path: str, language: str = "zh") -> str:
    segments, _info = get_model().transcribe(
        wav_path,
        language=language,
        beam_size=5,
        initial_prompt="以下是一段简体中文普通话：",
    )
    return "".join(segment.text for segment in segments).strip()
