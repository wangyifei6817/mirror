"""Build small self-contained feature arrays for the wake-word trainer.

Avoids downloading multi-GB third-party corpora for the offline prototype.
"""
import sys
import wave
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parent.parent
WAKE = ROOT / "wakeword"
TOTAL_LENGTH = 32000  # 2 s at 16 kHz, the trainer's minimum clip length
VAL_PHRASES = 0  # keep every generic-speech clip in the training background
VAL_NEGATIVES = 10  # held-out noise clips for false-positive validation
GENERIC_PHRASES = [
    "今天天气不错", "打开客厅的灯", "播放一首歌", "设置明早七点闹钟",
    "帮我查一下路线", "关闭卧室空调", "提醒我下午开会", "讲个笑话",
    "现在几点了", "读一条新闻", "把音量调小一点", "连接蓝牙音箱",
    "明天会下雨吗", "推荐一家餐厅", "给妈妈打电话", "翻译这句话",
    "记下这个想法", "解释一下量子力学", "算一下总和", "晚安",
]


def read_wav(path: Path):
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    return sr, pcm


def to_16k(pcm: np.ndarray, sr: int) -> np.ndarray:
    if sr == 16000:
        return pcm
    return np.clip(
        resample_poly(pcm.astype(np.float64), 16000, sr), -32768, 32767
    ).astype(np.int16)


def as_two_second_chunks(pcm: np.ndarray) -> list[np.ndarray]:
    if len(pcm) < TOTAL_LENGTH:
        pcm = np.pad(pcm, (0, TOTAL_LENGTH - len(pcm)))
    return [
        pcm[i : i + TOTAL_LENGTH]
        for i in range(0, len(pcm) - TOTAL_LENGTH + 1, TOTAL_LENGTH)
    ]


def main() -> None:
    sys.path.insert(0, str(ROOT / "backend"))
    from app.voice.tts import synthesize_piper_variant
    from openwakeword.utils import AudioFeatures

    tmp = WAKE / "_generic_tmp.wav"
    train_clips: list[np.ndarray] = []
    val_clips: list[np.ndarray] = []
    n_phrases = len(GENERIC_PHRASES)
    for ndx, phrase in enumerate(GENERIC_PHRASES):
        synthesize_piper_variant(phrase, str(tmp))
        sr, pcm = read_wav(tmp)
        chunks = as_two_second_chunks(to_16k(pcm, sr))
        target = train_clips if ndx < n_phrases - VAL_PHRASES else val_clips
        target.extend(chunks)
        tmp.unlink(missing_ok=True)
    negative_paths = sorted((WAKE / "negative").glob("*.wav"))
    for ndx, path in enumerate(negative_paths):
        sr, pcm = read_wav(path)
        chunks = as_two_second_chunks(to_16k(pcm, sr))
        target = train_clips if ndx < len(negative_paths) - VAL_NEGATIVES else val_clips
        target.extend(chunks)

    x = np.stack(train_clips)
    print(f"clips: {x.shape}")
    features = AudioFeatures(inference_framework="onnx")
    expected_shape = features.get_embedding_shape(TOTAL_LENGTH // 16000)
    embeddings = features.embed_clips(x, batch_size=16).astype(np.float32)
    print(f"expected input shape: {expected_shape}, embeddings: {embeddings.shape}")
    assert embeddings.shape[1:] == expected_shape, "feature shape mismatch"

    val = features.embed_clips(
        np.stack(val_clips), batch_size=16
    ).astype(np.float32)
    assert val.shape[1:] == expected_shape, "validation feature shape mismatch"

    np.save(WAKE / "background_features.npy", embeddings)
    np.save(WAKE / "validation_features.npy", val.reshape(-1, val.shape[-1]))
    print(
        f"saved background_features.npy ({embeddings.shape[0]} clips) and "
        f"validation_features.npy ({val.shape[0]} clips)"
    )


if __name__ == "__main__":
    main()
