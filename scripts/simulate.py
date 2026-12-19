"""12 demo customers with synthetic voices go through the whole flow via speech recognition.

Persona age is imitated by the pitch and tempo of synthesised speech; these are NOT recordings of people.
Output: docs/simulation.json and docs/audio/*.wav
"""
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import nlu, speech  # noqa: E402
from app.agent import Session  # noqa: E402
from app.knowledge import Knowledge  # noqa: E402

# name, group, voice, pitch shift, tempo, channel, expected outcome, lines. The first 6 are from the video (two rounds).
P = [
 ("Нина Петровна, 72", "senior", "irina", .92, .86, "phone", "connect", ["Здравствуйте. Я на пенсии, летом живу на даче. Лесная, дом восемь.", "Живу одна, смотрю сериалы и новости.", "Значит, напора хватит, и кино не будет зависать.", "Давайте первый вариант.", "Роутер купила в две тысячи пятнадцатом году.", "Да, оформляйте."]),
 ("Артём, 15", "teen", "denis", 1.12, 1.08, "chat", "draft", ["Мне пятнадцать лет. Морская, дом двенадцать.", "Нас трое, играю в игры.", "Значит, всё скачается быстрее и не будет лагать.", "Давайте первый вариант.", "У меня гигабитный роутер.", "Да, оформляйте."]),
 ("Марина, 34", "adult", "irina", 1.0, 1.04, "chat", "connect+router", ["Мне тридцать четыре года. Морская, дом двенадцать.", "Мы с мужем работаем из дома, у нас созвоны.", "Значит, сможем работать одновременно и не мешать друг другу.", "А когда акция закончится, сколько мы будем платить?", "Давайте первый вариант.", "Роутер с портами на сто мегабит.", "Да, оформляйте."]),
 ("Галина Ивановна, 68", "senior", "irina", .88, .84, "phone", "learn", ["Я на пенсии. Парковая, дом пять.", "Живу одна, смотрю телевизор и фильмы.", "Не понимаю, объясните проще.", "Я целый день на кухне, пироги пеку.", "Значит, всё будет готовиться сразу и никто не ждёт."]),
 ("Соня, 16", "teen", "irina", 1.14, 1.1, "chat", "learn", ["Мне шестнадцать лет. Лесная, дом восемь.", "Живу с мамой и папой, смотрим кино.", "Значит, все смогут смотреть одновременно."]),
 ("Сергей, 40", "adult", "dmitri", 1.0, 1.0, "chat", "learn", ["Мне сорок лет. Лесная, дом восемь.", "Нас двое, смотрим фильмы.", "Значит, можно смотреть сразу несколько фильмов."]),
 ("Денис, 31, переезд", "adult", "denis", .98, 1.0, "chat", "check", ["Мне тридцать один год. Садовая, восемнадцать, корпус один.", "Нас двое, видеозвонки.", "Ой, корпус не тот. Садовая восемнадцать, корпус два.", "Да, оформите проверку."]),
 ("Ольга, 52", "adult", "irina", .96, .96, "chat", "left", ["Мне пятьдесят два года. Парковая, дом пять.", "Нас трое, смотрим фильмы.", "Нет, это дорого, я подумаю."]),
 ("Виктор Ильич, 66", "senior", "dmitri", .9, .86, "phone", "connect", ["Я пенсионер. Парковая, дом пять.", "Живу один, смотрю телевизор.", "Давайте первый вариант.", "Какой роутер, я не знаю.", "Да, оформляйте."]),
 ("Алина, 19", "adult", "irina", 1.08, 1.1, "chat", "connect", ["Мне девятнадцать лет. Морская, дом двенадцать.", "Нас трое, сериалы и игры.", "Давайте первый вариант.", "У меня гигабитный роутер.", "Да, оформляйте."]),
 ("Руслан, 39", "adult", "ruslan", .96, 1.02, "phone", "check", ["Мне тридцать девять. Улица Новая, дом семь.", "Да, оформите проверку."]),
 ("Кирилл, 17", "teen", "ruslan", 1.1, 1.08, "chat", "draft", ["Мне семнадцать. Студенческая, дом три.", "Живу с родителями, смотрю фильмы и играю в игры.", "Давайте первый вариант.", "Роутер с портами на сто мегабит.", "Да, оформляйте."]),
]


def pitch(samples, k):
    n = int(len(samples) / k)
    return np.interp(np.arange(n) * k, np.arange(len(samples)), samples).astype("float32")


def words(t):
    return nlu.norm(t).replace("-", " ").split()


def distance(a, b):
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (x != y))
    return d[-1]


def main():
    out = ROOT / "docs" / "audio"
    out.mkdir(parents=True, exist_ok=True)
    knowledge, result = Knowledge(), []
    errors = total = 0
    asr_time = asr_audio = tts_time = tts_audio = 0.0
    speech.synthesize("разогрев")
    speech.transcribe(speech.wav_bytes(np.zeros(16000, dtype="float32"), 16000))
    for n, (name, group, voice, tone, tempo, channel, expected, lines) in enumerate(P, 1):
        s, turns = Session(knowledge, channel), []
        for i, line in enumerate(lines):
            clip = out / f"{n:02d}_{i}_client.wav"
            if not clip.exists():  # existing recordings are reused so that a run is repeatable
                samples, rate = speech.synthesize(line, voice, speed=tempo / tone)
                clip.write_bytes(speech.wav_bytes(pitch(samples, tone), rate))
            wav = clip.read_bytes()
            seconds = sf.info(clip).duration
            t = time.time()
            heard = speech.transcribe(wav)
            asr_time += time.time() - t
            asr_audio += seconds
            errors += distance(words(line), words(heard))
            total += len(words(line))
            reply = s.handle(heard)
            t = time.time()
            ans, r2 = speech.synthesize(reply)
            tts_time += time.time() - t
            tts_audio += len(ans) / r2
            turns.append({"said": line, "heard": heard, "reply": reply, "group": s.group, "domain": s.domain, "source": s.source, "state": s.state})
        understood = any(e["kind"] == "understood" for e in s.events)
        if s.state == "left":
            got = "left"
        elif not s.order:
            got = "learn" if understood else "none"
        elif s.order["type"].startswith("Черновик"):
            got = "draft"
        elif "проверка" in s.order["type"].lower():
            got = "check"
        else:
            got = "connect+router" if s.order["router"] else "connect"
        result.append({"name": name, "group": group, "voice": voice, "channel": channel, "expected": expected,
                       "got": got, "group_ok": s.group in (group, None), "order": s.order, "turns": turns})
        print(f"{n:2} {name:22} {str(s.group):7} expected {expected:15} got {got}")
    metrics = {"personas": len(P), "success": sum(r["expected"] == r["got"] for r in result),
               "turns": sum(len(r["turns"]) for r in result),
               "group_ok": sum(r["group_ok"] for r in result), "knowledge": knowledge.table(), "wer": errors / total,
               "asr_rtf": asr_time / asr_audio, "tts_rtf": tts_time / tts_audio,
               "client_audio_s": asr_audio, "agent_audio_s": tts_audio}
    (ROOT / "docs" / "simulation.json").write_text(
        json.dumps({"metrics": metrics, "personas": result}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(metrics)


if __name__ == "__main__":
    main()
