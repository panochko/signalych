"""Rule-based parsing of the visitor's free-form speech (works for ASR text too)."""
import difflib
import re

NUM = {"один": 1, "одна": 1, "одного": 1, "два": 2, "две": 2, "двое": 2, "вдвоем": 2, "три": 3, "трое": 3,
       "втроем": 3, "четыре": 4, "четверо": 4, "вчетвером": 4, "пять": 5, "пятеро": 5, "шесть": 6, "семь": 7,
       "восемь": 8, "девять": 9, "десять": 10, "одиннадцать": 11, "двенадцать": 12, "тринадцать": 13,
       "четырнадцать": 14, "пятнадцать": 15, "шестнадцать": 16, "семнадцать": 17, "восемнадцать": 18,
       "девятнадцать": 19, "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50, "шестьдесят": 60,
       "семьдесят": 70, "восемьдесят": 80}
STREETS = {"лесн": "лесная", "садов": "садовая", "парков": "парковая", "студенческ": "студенческая",
           "морск": "морская"}


def norm(text):
    t = text.lower().replace("ё", "е")
    t = re.sub(r"[^\w\s-]", " ", t)
    t = re.sub(r"\bнастро[ейи]\b", "нас 3", t)  # a common ASR merge of «нас трое» ("there are three of us")
    return " ".join(str(NUM.get(w, w)) for w in t.split())


def address(text):
    """(street, number) or None. Unknown streets are recognised too, via the word «улица» ("street")."""
    t = norm(text)
    street = next((full for stem, full in STREETS.items() if re.search(rf"\b{stem}\w*", t)), None)
    if not street:
        m = re.search(r"\b(?:улиц\w*|ул|проспект\w*)\s+([а-я-]+)", t)
        street = m.group(1) if m else None
    if not street:
        return None
    tail = t[t.find(street[:5]):]
    house = re.search(r"\b(\d+)\b", tail)
    if not house:
        return None
    korp = re.search(r"\b(?:корпус\w*|корп|к)\s*(\d+)", tail)
    return f"{street} {house.group(1)}" + (f"к{korp.group(1)}" if korp else "")


def similar_street(text):
    """A similar known street, if recognition got a letter wrong. Needs the customer's confirmation."""
    t = norm(text)
    house = re.search(r"\b\d+\b", t)
    if not house or address(text):
        return None
    for word in t[:house.start()].split():
        close = difflib.get_close_matches(word, STREETS.values(), n=1, cutoff=0.7)
        if close:
            return f"{close[0]} {house.group()}"
    return None


def needs(text):
    t = norm(text)
    found = {}
    m = (re.search(r"\b(?:нас|живем|живет|живут)\s+(\d)\b", t) or re.search(r"\b(\d)\s*(?:человек|жильц)", t))
    if m:
        found["people"] = int(m.group(1))
    elif re.search(r"\b(?:живу|я)\s+(?:один|одна|1)\b", t):
        found["people"] = 1
    elif re.search(r"\bс (?:мужем|женой)\b|\bмы 2\b", t):
        found["people"] = 2
    elif re.search(r"\bс мамой и папой\b|\bс родителями\b", t):
        found["people"] = 3
    uses = set()
    for key, rx in {"calls": r"созвон|видеозвон|конференц|зум|удален|из дома|по видео",
                    "video": r"фильм|сериал|кино|видео\b|мультик|телевизор|новост|4к|4k|ютуб",
                    "games": r"игр|стим|консол|приставк|шутер|качаю"}.items():
        if re.search(rx, t):
            uses.add(key)
    if uses:
        found["uses"] = uses
    return found


def router(text):
    """'slow' = 100 Mbit/s ports, 'fast' = gigabit, 'unknown' = does not know, None = not about a router."""
    t = norm(text).replace("-", " ")
    if re.search(r"(?:wr|вр|дабл ю эр)\s*84[01]|тл вр 84|по[рв]т\w* (?:по |на |до )?(?:100|сто)\b|100 мегабит\w* порт|\b100 мбит", t):
        return "slow"
    if re.search(r"гигабит|гигабайт|гбит|wr\s*3000|вр 3000|wi\s*fi 6|вай фай 6", t):
        return "fast"
    m = re.search(r"\b(20[01]\d|202\d)\b", t)
    years = re.search(r"(\d+)\s*(?:лет|года)\s*(?:назад)?", t)
    age = 2026 - int(m.group(1)) if m else int(years.group(1)) if years else None
    if age is not None:
        return "old" if age >= 7 else "unknown"
    if re.search(r"стар\w+ (?:роутер|коробоч)|роутер\w* стар", t):
        return "old"
    if re.search(r"не знаю|не помню|без понятия", t):
        return "unknown"
    return None


def confused(t):
    return bool(re.search(r"не понял|не поняла|не понимаю|не пойму|не понятно|непонятно|проще|попроще|что это значит|объясни\w* еще", norm(t)))


def understood(t):
    return bool(re.search(r"^(?:а |ну |вот )?(?:теперь )?(?:понятно|понял|поняла|ясно)\b", norm(t)))


def yes(t):
    return bool(re.search(r"\b(?:да|давайте|согласен|согласна|оформляйте|оформляем|подтверждаю|хорошо|беру)\b", norm(t)))


def no(t):
    return bool(re.search(r"\b(?:нет|не надо|не буду|откажусь|подумаю|дорого)\b", norm(t)))


def wants_human(t):
    return bool(re.search(r"оператор|живо\w+ человек|с человеком|менеджера позовите|позовите менеджера", norm(t)))


def age_group(text):
    """teen / adult / senior from what the person said about themselves. The voice is not analysed."""
    t = norm(text)
    m = re.search(r"\b(?:мне|нам)(?: уже| по| обоим по)? (\d0 \d|\d{2})\b(?! (?:мегабит|мбит|рубл))", t)
    if m:
        age = sum(map(int, m.group(1).split()))
        return "teen" if age < 18 else "senior" if age >= 60 else "adult"
    if re.search(r"пенси|\bвнук|\bвнуч", t):
        return "senior"
    if re.search(r"школьни|в \d+ классе|нет 18|подросток", t):
        return "teen"
    if re.search(r"взросл|работа(?:ю|ем)|с мужем|с женой", t):
        return "adult"
    return None


def after_promo(text):
    return bool(re.search(r"после акции|акция (?:законч|конч)|потом (?:сколько|платить|стоить)|сколько (?:будет )?потом", norm(text)))


def own_words(text):
    """Whether the person retold the meaning ("faster / more at once") rather than just saying «понятно» ("got it")."""
    return bool(re.search(r"быстр|одновремен|сразу|вместе|всем хват|не (?:будет |будут |буду |придется )?(?:меша|вис|тормоз|жда|лага|стоя)"
                          r"|(?:больше|хватит) \w+|напор|без (?:зависан|лаг|тормоз)", norm(text)))


def budget(t):
    m = re.search(r"(?:до|бюджет\w*|не дороже)\s*(\d{3,4})", norm(t))
    return int(m.group(1)) if m else None
