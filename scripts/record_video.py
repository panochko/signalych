"""Video demo: the real interface and server, fed with recordings of synthetic voices.

Needs playwright, ffmpeg and a running server (python -m app.server). Run scripts/simulate.py first.
"""
import base64
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import soundfile as sf
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import speech  # noqa: E402

URL = "http://127.0.0.1:8000"
AUDIO = ROOT / "docs" / "audio"
SPEED = 1.45
tmp = Path(tempfile.mkdtemp())
parts = []


def segment(page, audio=None, seconds=None):
    n = len(parts)
    png, out = tmp / f"{n}.png", tmp / f"{n}.mp4"
    page.screenshot(path=str(png))
    src = ["-i", str(audio)] if audio else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono"]
    length = seconds or sf.info(audio).duration / SPEED + 0.25
    af = f"atempo={SPEED},apad" if audio else "apad"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(png), *src, "-t", f"{length:.2f}",
                    "-vf", "fps=15,format=yuv420p", "-af", af, "-c:v", "libx264", "-tune", "stillimage",
                    "-crf", "26", "-c:a", "aac", "-b:a", "80k", "-ar", "44100", "-ac", "1", str(out)], check=True)
    parts.append(out)


def card(page, title, lines, seconds):
    page.set_content("<body style='margin:0;background:#0e1630;color:#fff;font-family:Inter,sans-serif;display:flex;"
                     "flex-direction:column;justify-content:center;height:100vh;padding:0 90px'>"
                     f"<h1 style='font-size:52px;margin:0 0 24px'>{title}</h1>"
                     + "".join(f"<p style='font-size:28px;margin:8px 0;color:#c9d4f5'>{x}</p>" for x in lines))
    segment(page, seconds=seconds)


def badge(page, text):
    page.evaluate("""c=>{const d=document.createElement('div');d.id='badge';d.textContent=c;d.style.cssText=
        'position:fixed;left:16px;bottom:16px;background:#ffd24a;color:#16203a;padding:12px 16px;border-radius:12px;max-width:290px;font:600 16px/1.35 Inter,sans-serif;z-index:9';
        document.body.append(d)}""", text)


def say(page, text):
    voice = tmp / "agent.wav"
    voice.write_bytes(speech.wav_bytes(*speech.synthesize(text)))
    segment(page, voice)


def dialog(page, persona, caption, plan, phone=False):
    """plan: one item per customer line. None: the line passes without being shown;
    a function: the line is shown and the selected part of the reply is read aloud."""
    bubbles = "#cap div" if phone else ".b"
    page.goto(URL + ("/phone" if phone else "/"))
    page.wait_for_selector(bubbles)
    if phone:
        page.evaluate("window.mute=true")
    else:
        page.uncheck("#speak")
    badge(page, caption)
    for i, part in enumerate(plan):
        clip = AUDIO / f"{persona:02d}_{i}_client.wav"
        count = page.locator(bubbles).count()
        page.evaluate("a=>send({audio:a,speak:false})", base64.b64encode(clip.read_bytes()).decode())
        page.wait_for_function("([s,n])=>document.querySelectorAll(s).length>=n+2", arg=[bubbles, count])
        if part is None:
            continue
        last = "s=>{const a=[...document.querySelectorAll(s)].pop();a.style.visibility=%s}"
        reply = page.locator(bubbles).last.inner_text()
        page.evaluate(last % "'hidden'", bubbles)
        segment(page, clip)
        page.evaluate(last % "''", bubbles)
        say(page, part(reply))
    segment(page, seconds=1.2)


def explanation(r):
    m = re.search(r"\d+ мегабит — это.*?\.", r)
    return m.group() if m else r


def first(r):
    return re.split(r"(?<=[.!?]) ", r)[0]


def first_two(r):
    return " ".join(re.split(r"(?<=[.!?]) ", r)[:2])


def remembered(r):
    return r.split(" Берём")[0].split(" Запомнил")[0] + " Запомнил."


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    card(page, "Круг 1: знакомство", ["Подросток и взрослый пишут маскоту, пенсионерка звонит.",
                                      "Голоса синтезированы, возраст имитирован. Адреса учебные. Запись сокращена."], 3.5)
    dialog(page, 2, "Подросток, 15 · чат: сравнение с играми", [None, explanation, remembered, None, None, first])
    dialog(page, 3, "Взрослый, 34 · чат: «а после акции сколько?» и старый роутер",
           [None, None, None, first, None, first, None])
    dialog(page, 1, "Пенсионерка, 72 · звонок (эмуляция): дача и шланг",
           [None, explanation, remembered, None, None, first], phone=True)
    card(page, "Круг 2: агент уже кое-что знает", ["Новые клиенты тех же групп получают сравнения,",
                                                   "которые в их группе уже поняли."], 2.5)
    dialog(page, 5, "Подросток, 16: то, что сработало у подростков", [None, explanation, None])
    dialog(page, 6, "Взрослый, 40: то, что сработало у взрослых", [None, explanation, None])
    dialog(page, 4, "Пенсионерка, 68 · звонок: не поняла — агент учится",
           [None, explanation, first_two, explanation, remembered], phone=True)
    page.goto(URL + "/manager")
    page.wait_for_selector("table")
    page.evaluate("()=>{const g=document.getElementById('g');g.prepend(g.children[4])}")
    badge(page, "База знаний пополнилась: пенсионерам понятна и «кухня»")
    segment(page, seconds=4.5)
    browser.close()

listing = tmp / "list.txt"
listing.write_text("".join(f"file '{x}'\n" for x in parts))
out = ROOT / "docs" / "demo.mp4"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
                "-c", "copy", "-movflags", "+faststart", str(out)], check=True)
print(out, f"{out.stat().st_size / 1e6:.1f} MB")
