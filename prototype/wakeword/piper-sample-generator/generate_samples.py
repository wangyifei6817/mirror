"""Minimal Piper sample generator for openWakeWord's train.py.

The prototype generates its positives up front, but train.py imports this
module unconditionally, so it must exist and be functional.
"""
import sys
import wave
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))


def generate_samples(
    text,
    max_samples,
    batch_size=32,
    output_dir=".",
    noise_scales=None,
    noise_scale_ws=None,
    length_scales=None,
    **kwargs,
):
    from app.voice.tts import synthesize_piper_variant

    texts = [text] if isinstance(text, str) else list(text)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    length_scales = length_scales or [1.0]
    noise_scales = noise_scales or [0.667]
    noise_scale_ws = noise_scale_ws or [0.8]

    made = 0
    for i in range(max_samples):
        phrase = texts[i % len(texts)]
        tmp = out / f"_tmp_{i}.wav"
        synthesize_piper_variant(
            phrase,
            str(tmp),
            length_scale=length_scales[i % len(length_scales)],
            noise_scale=noise_scales[i % len(noise_scales)],
            noise_w_scale=noise_scale_ws[i % len(noise_scale_ws)],
        )
        with wave.open(str(tmp), "rb") as wf:
            sr = wf.getframerate()
            pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
        if sr != 16000:
            pcm = np.clip(
                resample_poly(pcm.astype(np.float64), 16000, sr), -32768, 32767
            ).astype(np.int16)
        with wave.open(str(out / f"sample_{i:05d}.wav"), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(pcm.tobytes())
        tmp.unlink(missing_ok=True)
        made += 1
    return made
