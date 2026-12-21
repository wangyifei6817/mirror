"""Generate Chinese wake-word positives (Piper) and noise negatives.

All outputs are 16 kHz mono 16-bit PCM wav, as openWakeWord expects.
"""
import sys
import wave
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parent.parent
WAKE = ROOT / "wakeword"
POSITIVE = WAKE / "positive"
NEGATIVE = WAKE / "negative"
PHRASE = "小镜小镜"
N_POSITIVE = 50
N_NEGATIVE = 40
TARGET_SR = 16000


def write_wav(path: Path, pcm: np.ndarray, samplerate: int = TARGET_SR) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(samplerate)
        wf.writeframes(np.asarray(pcm, dtype=np.int16).tobytes())


def to_int16_clipped(pcm: np.ndarray) -> np.ndarray:
    """Resampling can overshoot int16 range; clip instead of wrapping."""
    return np.clip(pcm, -32768, 32767).astype(np.int16)


def read_wav(path: Path):
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    return sr, pcm


def generate_positives() -> None:
    sys.path.insert(0, str(ROOT / "backend"))
    from app.voice.tts import synthesize_piper_variant

    tmp = POSITIVE / "_piper_tmp.wav"
    rng = np.random.default_rng(42)
    seen: set[bytes] = set()
    for i in range(N_POSITIVE):
        # Continuous, seeded prosody so every sample stays unique.
        for _attempt in range(20):
            length_scale = float(rng.uniform(0.8, 1.25))
            noise_scale = float(rng.uniform(0.4, 1.0))
            noise_w_scale = float(rng.uniform(0.5, 1.1))
            synthesize_piper_variant(
                PHRASE,
                str(tmp),
                length_scale=length_scale,
                noise_scale=noise_scale,
                noise_w_scale=noise_w_scale,
            )
            data = tmp.read_bytes()
            if data not in seen:
                seen.add(data)
                break
        sr, pcm = read_wav(tmp)
        pcm16 = to_int16_clipped(pcm)
        if sr != TARGET_SR:
            pcm16 = to_int16_clipped(
                resample_poly(pcm.astype(np.float64), TARGET_SR, sr)
            )
        write_wav(POSITIVE / f"xiaojing_{i:03d}.wav", pcm16)
        tmp.unlink(missing_ok=True)
    assert len(seen) == N_POSITIVE, f"expected unique samples, got {len(seen)}"
    print(f"generated {N_POSITIVE} unique positive samples in {POSITIVE}")


def generate_negatives() -> None:
    rng = np.random.default_rng(42)
    for i in range(N_NEGATIVE):
        seconds = 3
        white = rng.standard_normal(seconds * TARGET_SR)
        # Pink-ish noise: 1/sqrt(f) spectral shaping.
        spectrum = np.fft.rfft(white)
        freqs = np.maximum(np.fft.rfftfreq(len(white), 1 / TARGET_SR), 1)
        spectrum /= np.sqrt(freqs)
        noise = np.fft.irfft(spectrum, n=len(white))
        noise = noise / np.max(np.abs(noise)) * 12000
        write_wav(NEGATIVE / f"noise_{i:03d}.wav", to_int16_clipped(noise))
    print(f"generated {N_NEGATIVE} negative samples in {NEGATIVE}")


if __name__ == "__main__":
    POSITIVE.mkdir(parents=True, exist_ok=True)
    NEGATIVE.mkdir(parents=True, exist_ok=True)
    generate_positives()
    generate_negatives()
