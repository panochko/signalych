"""Скачивает модели речи (около 450 МБ) с GitHub Releases проекта sherpa-onnx.

Загрузка докачивается: при обрыве соединения скрипт продолжит с того же места.
"""
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
MODELS = Path(__file__).resolve().parent.parent / "models"
FILES = ["asr-models/sherpa-onnx-nemo-transducer-punct-giga-am-v3-russian-2025-12-16"] + [
    f"tts-models/vits-piper-ru_RU-{v}-medium" for v in ("denis", "dmitri", "irina", "ruslan")]
ATTEMPTS = 30


def download(url: str, dest: Path) -> None:
    """Качает файл с докачкой (заголовок Range) и повторами при обрыве."""
    for attempt in range(1, ATTEMPTS + 1):
        have = dest.stat().st_size if dest.exists() else 0
        req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                if have and resp.status != 206:  # сервер не умеет докачку: начинаем сначала
                    have = 0
                total = have + int(resp.headers.get("Content-Length", 0))
                with open(dest, "ab" if have else "wb") as out:
                    while chunk := resp.read(1 << 20):
                        out.write(chunk)
                        have += len(chunk)
                        print(f"\r  {have >> 20} из {total >> 20} МБ", end="", flush=True)
            print()
            if total and have < total:
                raise OSError("файл получен не целиком")
            return
        except (urllib.error.URLError, OSError, TimeoutError) as err:
            if isinstance(err, urllib.error.HTTPError) and err.code == 416:
                return  # файл уже скачан целиком
            print(f"\n  обрыв ({err}); попытка {attempt} из {ATTEMPTS}, продолжаю...")
            time.sleep(min(2 * attempt, 15))
    raise SystemExit("Не удалось скачать. Проверьте сеть или VPN и запустите скрипт ещё раз: он продолжит с места обрыва.")


MODELS.mkdir(exist_ok=True)
for item in FILES:
    name = item.split("/")[1]
    if (MODELS / name).exists():
        continue
    print("Скачиваю", name)
    archive = MODELS / (name + ".tar.bz2")
    download(f"{BASE}/{item}.tar.bz2", archive)
    with tarfile.open(archive) as tar:
        tar.extractall(MODELS, filter="data")
    archive.unlink()
print("Готово")
