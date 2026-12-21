"""Text-to-speech: offline Piper (default) and online Edge fallback."""
import wave
from pathlib import Path

from .. import config

EDGE_VOICE = "zh-CN-XiaoxiaoNeural"
VOICE_NAME = "zh_CN-huayan-medium.onnx"


def resolve_piper_voice() -> str:
    """Find the Chinese Piper voice across install layouts."""
    candidates = [
        Path(config.PIPER_VOICE) if config.PIPER_VOICE else None,
        Path.home() / ".cache" / "piper" / VOICE_NAME,
        Path.cwd() / VOICE_NAME,
        Path(__file__).resolve().parents[2] / VOICE_NAME,
    ]
    for candidate in candidates:
        if candidate and candidate.exists():
            return str(candidate)
    raise FileNotFoundError(
        f"Piper voice {VOICE_NAME} not found. Download it into ~/.cache/piper "
        "or set PIPER_VOICE to its path: "
        "python -m piper_tts.download_voices zh_CN-huayan-medium"
    )


def synthesize_piper_variant(
    text: str,
    out_path: str,
    length_scale: float = 1.0,
    noise_scale: float = 0.667,
    noise_w_scale: float = 0.8,
) -> str:
    """Piper synthesis with adjustable prosody (used for wake-word samples)."""
    from piper_tts import PiperVoice, SynthesisConfig

    voice = PiperVoice.load(resolve_piper_voice())
    config = SynthesisConfig(
        length_scale=length_scale,
        noise_scale=noise_scale,
        noise_w_scale=noise_w_scale,
    )
    with wave.open(str(out_path), "wb") as wf:
        voice.synthesize_wav(text, wf, syn_config=config)
    return str(out_path)


def synthesize(text: str, out_path: str, engine: str = "piper") -> str:
    if engine == "piper":
        return synthesize_piper_variant(text, out_path)
    if engine == "edge":
        if config.MOCK_MODE:
            raise ValueError("edge TTS is disabled in MOCK_MODE; use engine='piper'")
        import edge_tts

        edge_tts.Communicate(text, EDGE_VOICE).save_sync(str(out_path))
        return str(out_path)
    raise ValueError(f"unknown TTS engine: {engine}")
