"""Local speech without external APIs: GigaAM-v3 (recognition) and Piper (synthesis) via sherpa-onnx."""
import io
import re
import threading
from pathlib import Path

import numpy as np
import soundfile as sf

MODELS = Path(__file__).resolve().parent.parent / "models"
ASR_DIR = "sherpa-onnx-nemo-transducer-punct-giga-am-v3-russian-2025-12-16"
_cache, _lock = {}, threading.Lock()


def available():
    return (MODELS / ASR_DIR / "encoder.int8.onnx").exists() and (MODELS / "vits-piper-ru_RU-denis-medium").exists()


def _asr():
    if "asr" not in _cache:
        import sherpa_onnx
        d = MODELS / ASR_DIR
        _cache["asr"] = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.onnx"), joiner=str(d / "joiner.onnx"),
            tokens=str(d / "tokens.txt"), model_type="nemo_transducer", num_threads=2)
    return _cache["asr"]


def _tts(voice):
    if voice not in _cache:
        import sherpa_onnx
        d = MODELS / f"vits-piper-ru_RU-{voice}-medium"
        vits = sherpa_onnx.OfflineTtsVitsModelConfig(
            model=str(d / f"ru_RU-{voice}-medium.onnx"), tokens=str(d / "tokens.txt"), data_dir=str(d / "espeak-ng-data"))
        _cache[voice] = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(vits=vits, num_threads=2)))
    return _cache[voice]


def transcribe(wav_bytes):
    data, rate = sf.read(io.BytesIO(wav_bytes), dtype="float32", always_2d=True)
    with _lock:
        rec = _asr()
        stream = rec.create_stream()
        stream.accept_waveform(rate, data.mean(axis=1))
        rec.decode_stream(stream)
        return stream.result.text.strip()


def speakable(text):
    for a, b in {"₽/мес": " рублей в месяц", "₽": " рублей", "Мбит/с": " мегабит", "4K": "четыре ка",
                 "Cudy WR3000": "Кьюди", "Wi-Fi": "вай фай", "SkyNet": "Скайнет", "«": "", "»": "",
                 "1)": "первый:", "2)": "второй:", "SN-": "эс эн ", "ГБ": "гигабайт"}.items():
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text)


def synthesize(text, voice="denis", speed=1.0):
    with _lock:
        audio = _tts(voice).generate(speakable(text), speed=speed)
    return np.asarray(audio.samples, dtype="float32"), audio.sample_rate


def wav_bytes(samples, rate):
    buf = io.BytesIO()
    sf.write(buf, samples, rate, format="WAV", subtype="PCM_16")
    return buf.getvalue()
