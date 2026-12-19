"""Downloads the speech models (about 450 MB) from the sherpa-onnx GitHub Releases.

Downloads are resumable: if the connection drops, the script continues from where it stopped.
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
    """Downloads a file with resume (Range header) and retries on connection loss."""
    for attempt in range(1, ATTEMPTS + 1):
        have = dest.stat().st_size if dest.exists() else 0
        req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                if have and resp.status != 206:  # the server does not support resuming: start over
                    have = 0
                total = have + int(resp.headers.get("Content-Length", 0))
                with open(dest, "ab" if have else "wb") as out:
                    while chunk := resp.read(1 << 20):
                        out.write(chunk)
                        have += len(chunk)
                        print(f"\r  {have >> 20} of {total >> 20} MB", end="", flush=True)
            print()
            if total and have < total:
                raise OSError("file received incompletely")
            return
        except (urllib.error.URLError, OSError, TimeoutError) as err:
            if isinstance(err, urllib.error.HTTPError) and err.code == 416:
                return  # the file is already fully downloaded
            print(f"\n  connection lost ({err}); attempt {attempt} of {ATTEMPTS}, resuming...")
            time.sleep(min(2 * attempt, 15))
    raise SystemExit("Download failed. Check your network or VPN and run the script again: it will resume where it stopped.")


MODELS.mkdir(exist_ok=True)
for item in FILES:
    name = item.split("/")[1]
    if (MODELS / name).exists():
        continue
    print("Downloading", name)
    archive = MODELS / (name + ".tar.bz2")
    download(f"{BASE}/{item}.tar.bz2", archive)
    with tarfile.open(archive) as tar:
        tar.extractall(MODELS, filter="data")
    archive.unlink()
print("Done")
