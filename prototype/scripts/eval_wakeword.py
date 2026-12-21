"""Evaluate a trained wake-word model: recall on positives, FP on noise and speech."""
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parent.parent
WAKE = ROOT / "wakeword"
sys.path.insert(0, str(ROOT / "backend"))

from app.voice.tts import synthesize_piper_variant  # noqa: E402
from app.voice.wake import DEFAULT_THRESHOLD, WakeListener  # noqa: E402

PHRASES = [
    "今天天气不错", "打开客厅的灯", "播放一首歌", "设置明早七点闹钟", "帮我查一下路线",
    "关闭卧室空调", "提醒我下午开会", "讲个笑话", "现在几点了", "读一条新闻",
]


def to_16k(pcm: np.ndarray, sr: int) -> np.ndarray:
    if sr == 16000:
        return pcm
    return np.clip(resample_poly(pcm.astype(np.float64), 16000, sr), -32768, 32767).astype(np.int16)


def read_wav(path: Path) -> tuple[int, np.ndarray]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    return sr, pcm


def main() -> None:
    model_path = sys.argv[1] if len(sys.argv) > 1 else str(WAKE / "models" / "xiaojing.onnx")
    listener = WakeListener(model_path=model_path, threshold=DEFAULT_THRESHOLD)

    pos = [float(listener.detect_file(str(WAKE / "positive" / f"xiaojing_{i:03d}.wav"))) for i in range(20)]
    noise = [float(listener.detect_file(str(WAKE / "negative" / f"noise_{i:03d}.wav"))) for i in range(20)]

    speech: list[float] = []
    tmp = Path(tempfile.gettempdir()) / "eval_wake.wav"
    for phrase in PHRASES:
        synthesize_piper_variant(phrase, str(tmp))
        sr, pcm = read_wav(tmp)
        tmp.unlink(missing_ok=True)
        out = Path(tempfile.gettempdir()) / "eval_wake_16k.wav"
        with wave.open(str(out), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(to_16k(pcm, sr).tobytes())
        speech.append(float(listener.detect_file(str(out))))

    t = DEFAULT_THRESHOLD
    print(f"model: {model_path}")
    print(f"positives  [{min(pos):.3f}, {max(pos):.3f}]")
    print(f"noise      [{min(noise):.3f}, {max(noise):.3f}]")
    print(f"speech     [{min(speech):.3f}, {max(speech):.3f}]")
    print(f"threshold {t}: recall={sum(s >= t for s in pos)}/20  "
          f"noiseFP={sum(s >= t for s in noise)}/20  speechFP={sum(s >= t for s in speech)}/10")


if __name__ == "__main__":
    main()
