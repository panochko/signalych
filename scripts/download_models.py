"""Скачивает модели речи (около 450 МБ) с GitHub Releases проекта sherpa-onnx."""
import tarfile
import urllib.request
from pathlib import Path

BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
MODELS = Path(__file__).resolve().parent.parent / "models"
FILES = ["asr-models/sherpa-onnx-nemo-transducer-punct-giga-am-v3-russian-2025-12-16"] + [
    f"tts-models/vits-piper-ru_RU-{v}-medium" for v in ("denis", "dmitri", "irina", "ruslan")]

MODELS.mkdir(exist_ok=True)
for item in FILES:
    name = item.split("/")[1]
    if (MODELS / name).exists():
        continue
    print("Скачиваю", name)
    archive = MODELS / (name + ".tar.bz2")
    urllib.request.urlretrieve(f"{BASE}/{item}.tar.bz2", archive)
    with tarfile.open(archive) as tar:
        tar.extractall(MODELS, filter="data")
    archive.unlink()
print("Готово")
