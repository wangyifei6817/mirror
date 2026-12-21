"""Text-to-speech: offline Piper (default) and online Edge fallback."""
import wave
from pathlib import Path

PIPER_VOICE = Path.home() / ".cache" / "piper" / "zh_CN-huayan-medium.onnx"
EDGE_VOICE = "zh-CN-XiaoxiaoNeural"


def synthesize_piper_variant(
    text: str,
    out_path: str,
    length_scale: float = 1.0,
    noise_scale: float = 0.667,
    noise_w_scale: float = 0.8,
) -> str:
    """Piper synthesis with adjustable prosody (used for wake-word samples)."""
    from piper_tts import PiperVoice, SynthesisConfig

    voice = PiperVoice.load(str(PIPER_VOICE))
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
        import edge_tts

        edge_tts.Communicate(text, EDGE_VOICE).save_sync(str(out_path))
        return str(out_path)
    raise ValueError(f"unknown TTS engine: {engine}")
