"""Knowledge base: which comparisons teenagers, adults and pensioners understand.

The age group is only a starting hypothesis. Order of choosing a comparison:
1) what the person talks about themselves; 2) what has already been confirmed in their group; 3) the default.
The base grows only when the customer retold the meaning in their own words.
Replies use only the vetted texts in this file, never the customers' own words.
"""
import json
import re
import threading
from pathlib import Path

GROUPS = {"teen": "подросток", "adult": "взрослый", "senior": "пенсионер"}
DEFAULT = {"teen": "video", "adult": "road", "senior": "road", None: "road"}

DOMAINS = {
 "road": {"name": "дорога", "words": r"\bдорог(?:а|и|у|е|ой)?\b|машин|водител|за рулем|такси|пробк",
   "speed": "{speed} мегабит — это как широкая дорога: чем шире, тем больше машин едут рядом и никто не стоит.",
   "router": "это узкий мостик на широкой дороге"},
 "water": {"name": "дача и шланг", "words": r"дач|огород|грядк|полив|шланг|водопровод",
   "speed": "{speed} мегабит — это как шланг на даче: чем он толще, тем на большее число грядок хватит напора сразу.",
   "router": "это тонкий переходник на толстом шланге"},
 "kitchen": {"name": "кухня и плита", "words": r"кухн|готов(?:лю|ить|ка)|пирог|плит|конфорк|пеку|варю",
   "speed": "{speed} мегабит — это как плита: чем больше конфорок, тем больше блюд готовится сразу и никто не ждёт.",
   "router": "это большая плита, на которой горит одна маленькая конфорка"},
 "games": {"name": "игры", "words": r"\bигр|майнкрафт|геймер|катк",
   "speed": "{speed} мегабит — это скорость загрузки: чем больше, тем быстрее скачается игра и тем меньше домашние мешают друг другу. Пинг тариф не гарантирует.",
   "router": "это мощный компьютер со старой видеокартой"},
 "video": {"name": "ролики и стримы", "words": r"ютуб|youtube|стрим|ролик|блог|тик ?ток",
   "speed": "{speed} мегабит — это сколько роликов можно смотреть сразу без крутящегося колёсика.",
   "router": "это чёткий ролик на старом мутном экране"},
 "work": {"name": "рабочие встречи", "words": r"работа(?:ю|ем)|созвон|офис|отчет|конференц",
   "speed": "{speed} мегабит — это как переговорка: чем она больше, тем больше людей работают одновременно и не мешают друг другу.",
   "router": "это большая переговорка с узкой дверью"},
}


def domain_in(text):
    t = text.lower().replace("ё", "е")
    return next((key for key, d in DOMAINS.items() if re.search(d["words"], t)), None)


class Knowledge:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.lock = threading.Lock()
        self.data = {"stats": {}, "review": []}
        if self.path and self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self):
        if self.path:
            self.path.parent.mkdir(exist_ok=True)
            self.path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")

    def _score(self, group, domain):
        ok, bad = self.data["stats"].get(f"{group}/{domain}", (0, 0))
        return (ok + 1) / (ok + bad + 2)

    def choose(self, group, said=None, exclude=()):
        """(comparison, where it came from)."""
        if said and said not in exclude:
            return said, "client"
        free = [d for d in DOMAINS if d not in exclude] or list(DOMAINS)
        proven = [d for d in free if self.data["stats"].get(f"{group}/{d}", (0, 0))[0]]
        if proven:
            return max(proven, key=lambda d: self._score(group, d)), "group"
        return (DEFAULT[group] if DEFAULT[group] in free else free[0]), "default"

    def record(self, group, domain, understood):
        if not group:
            return
        with self.lock:
            s = self.data["stats"].setdefault(f"{group}/{domain}", [0, 0])
            s[0 if understood else 1] += 1
            self._save()

    def for_review(self, group, phrase):
        """Unfamiliar image: never used in replies, goes to the psychologist and editor."""
        with self.lock:
            self.data["review"].append({"group": GROUPS.get(group, "not specified"), "phrase": phrase[:200]})
            self._save()

    def table(self):
        rows = []
        for key, (ok, bad) in self.data["stats"].items():
            group, domain = key.split("/")
            rows.append({"group": GROUPS[group], "domain": DOMAINS[domain]["name"], "ok": ok, "bad": bad})
        return sorted(rows, key=lambda r: (list(GROUPS.values()).index(r["group"]), -r["ok"]))
