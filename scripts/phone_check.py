"""How much worse speech is recognised in the telephone band (8 kHz, 300–3400 Hz). Needs ffmpeg.

The same recordings of the calling personas are compared before and after narrowing the band.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from app import speech  # noqa: E402
from simulate import P, distance, words  # noqa: E402

err = {"full": 0, "phone": 0}
total = clips = 0
out = Path(tempfile.mkdtemp()) / "phone.wav"
for n, person in enumerate(P, 1):
    if person[5] != "phone":
        continue
    for i, line in enumerate(person[7]):
        clip = ROOT / "docs" / "audio" / f"{n:02d}_{i}_client.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(clip), "-af", "highpass=f=300,lowpass=f=3400",
                        "-ar", "8000", "-c:a", "pcm_mulaw", str(out)], check=True)
        for key, path in (("full", clip), ("phone", out)):
            err[key] += distance(words(line), words(speech.transcribe(path.read_bytes())))
        total += len(words(line))
        clips += 1
result = {"clips": clips, "words": total, "wer_full": err["full"] / total, "wer_phone": err["phone"] / total}
(ROOT / "docs" / "phone_check.json").write_text(json.dumps(result, indent=1))
print(result)
