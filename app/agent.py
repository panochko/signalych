"""Main agent: one dialogue for both the mascot chat and the phone call.

Address → tasks → tariff and explanation → comprehension check → router → summary → order.
"""
import itertools
import json
from pathlib import Path

from . import nlu
from .knowledge import DOMAINS, GROUPS, Knowledge, domain_in

DATA = Path(__file__).resolve().parent.parent / "data"
CATALOG = json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))
HOUSES = json.loads((DATA / "addresses.json").read_text(encoding="utf-8"))["houses"]
TARIFFS = {t["id"]: t for t in CATALOG["tariffs"]}
ORDER_NUMBERS = itertools.count(1)
CHECK = "Проверю себя: что даст вам скорость побольше?"
ASK_FAMILIAR = "Давайте по-другому. Что вам ближе: кухня, дача, дорога, игры, ролики или работа?"


def estimate_need(people, uses):
    """Rough bandwidth need in Mbit/s. A prototype heuristic, to be tuned in the pilot."""
    per = 5 + (25 if "video" in uses else 0) + (10 if "calls" in uses else 0)
    return people * per + (150 if "games" in uses else 0)


def recommend(address, need, budget=None):
    """Up to two options, only from those available at the address. Fast enough first, then cheapest."""
    avail = [TARIFFS[i] for i in HOUSES[address]]
    if budget:
        avail = [t for t in avail if t["price"] <= budget]
    enough = sorted((t for t in avail if t["speed"] >= need), key=lambda t: (t["price"], -t["speed"]))
    return (enough or sorted(avail, key=lambda t: -t["speed"]))[:2]


def price(t):
    return f"{'от ' if t['from'] else ''}{t['price']} ₽"


class Session:
    greeting = "Здравствуйте! Я Сигналыч. Подберу интернет и проверю роутер. Назовите улицу и номер дома."

    def __init__(self, knowledge=None, channel="chat"):
        self.kb = knowledge or Knowledge()
        self.channel = channel
        self.state, self.group = "address", None
        self.slots = {"address": None, "pretty": None, "people": None, "uses": set(), "budget": None,
                      "tariff": None, "router": None, "add_router": False}
        self.options, self.open_questions, self.suggested = [], [], None
        self.interest, self.domain, self.source, self.tried = None, None, None, []
        self.awaiting_check, self.awaiting_familiar, self.pending_router = False, False, False
        self.log, self.events, self.order = [], [], None

    def handle(self, text):
        self.log.append(("client", text))
        reply = self._reply(text)
        self.log.append(("agent", reply))
        return reply

    def _event(self, kind, **kw):
        self.events.append({"kind": kind, "state": self.state, "group": self.group, **kw})

    # --- explanations and comprehension check
    def _explain(self, said=None):
        self.domain, self.source = self.kb.choose(self.group, said or self.interest, exclude=self.tried)
        self.tried.append(self.domain)
        self.awaiting_check = True
        text = DOMAINS[self.domain]["speed"].format(speed=self.options[0]["speed"])
        return f"{text} {CHECK}"

    def _confused(self):
        self._event("confused", domain=DOMAINS[self.domain]["name"])
        self.kb.record(self.group, self.domain, False)
        self.awaiting_check, self.awaiting_familiar = False, True
        return ASK_FAMILIAR

    def _familiar(self, text):
        said = domain_in(text)
        self.awaiting_familiar = False
        if not said or said in self.tried:
            self.kb.for_review(self.group, text)
        return "Хорошо. " + self._explain(said if said not in self.tried else None)

    def _reply(self, text):
        if self.state in ("done", "left"):
            return "Этот разговор завершён. Начните новый."
        if nlu.wants_human(text):
            self.state = "done"
            self._event("operator")
            return "Хорошо, передаю разговор оператору. Он увидит всё, что мы уже обсудили, и перезвонит."
        if self.awaiting_familiar:
            return self._familiar(text)
        if self.domain and nlu.confused(text):
            return self._confused()

        self.group = self.group or nlu.age_group(text)
        self.interest = self.interest or domain_in(text)

        if self.awaiting_check:
            if nlu.own_words(text):
                self.awaiting_check = False
                self.kb.record(self.group, self.domain, True)
                self._event("understood", domain=DOMAINS[self.domain]["name"])
                known = f" Запомнил: «{DOMAINS[self.domain]['name']}» — понятно, {GROUPS[self.group]}." if self.group else ""
                return f"Всё верно!{known} {self._question()}"
            if nlu.understood(text) and len(nlu.norm(text).split()) <= 2:
                self.awaiting_check = False  # a bare «понятно» ("got it") without a retelling is not recorded in the knowledge base
                return "Хорошо. " + self._question()
            self.awaiting_check = False

        if self.state in ("choose", "router", "confirm") and nlu.after_promo(text):
            return self._compare()

        new_addr, b = nlu.address(text), nlu.budget(text)
        found = nlu.needs(text)
        if "people" in found:
            self.slots["people"] = found["people"]
        self.slots["uses"] |= found.get("uses", set())
        if b:
            self.slots["budget"] = b
        if new_addr and new_addr != self.slots["address"]:
            return self._address(new_addr)
        if b and self.state in ("choose", "router", "confirm"):
            return self._offer()
        if self.state in ("router", "confirm") and any(w in nlu.norm(text) for w in ("другой тариф", "поменя", "передумал")):
            self.state = "choose"
            return self._question()
        return getattr(self, "_on_" + self.state)(text)

    def _address(self, addr):
        corrected = self.slots["address"] is not None
        pretty = addr.title().replace("К", ", корпус ") if "к" in addr.split()[-1] else addr.title()
        self.slots.update(address=addr, pretty=pretty, tariff=None, add_router=False)
        if addr not in HOUSES:
            self.state = "check"
            return f"{pretty}: этого дома нет в базе покрытия, подключение не обещаю. Оформить проверку адреса?"
        head = f"{'Исправил адрес. ' if corrected else ''}{pretty} есть в базе. "
        if "hochu100" not in HOUSES[addr]:
            head += "Акция за 325 рублей здесь не действует. "
        self.state = "needs"
        if self.slots["people"] and self.slots["uses"] and self.group:
            return head + self._offer()
        return head + self._question()

    def _question(self):
        s = self.slots
        if self.state == "address":
            return "Назовите улицу и номер дома."
        if self.state == "needs":
            if not s["people"]:
                return "Сколько человек живёт дома?"
            if not s["uses"]:
                return "Что делаете в интернете: фильмы, созвоны, игры?"
            return "Чтобы объяснить понятнее: вам нет восемнадцати, вы взрослый или на пенсии?"
        if self.state == "choose":
            return "Берём первый вариант или второй?" if len(self.options) > 1 else "Берём этот вариант?"
        if self.state == "router":
            return "Какой у вас роутер? Назовите модель или год покупки."
        if self.state == "check":
            return "Оформить проверку адреса?"
        t = TARIFFS[s["tariff"]]
        router = ", плюс роутер за 3500 ₽" if self.pending_router else ""
        who = " Договор оформит взрослый, я сохраню черновик." if self.group == "teen" else ""
        return f"Итак: {s['pretty']}, «{t['name']}», {price(t)} в месяц{router}.{who} Оформляю?"

    def _on_address(self, text):
        if self.suggested and nlu.yes(text):
            return self._address(self.suggested)
        self.suggested = nlu.similar_street(text)
        if self.suggested:
            return f"Я правильно понял: {self.suggested.title()}? Скажите «да» или повторите адрес."
        return "Не расслышал адрес. Например: «Лесная, дом восемь»."

    def _on_needs(self, text):
        bare = nlu.norm(text)
        if "дорог" in bare.split() or "дорого" in bare or "подумаю" in bare:
            return self._leave(text)
        numbers = [int(w) for w in bare.split() if w.isdigit() and 0 < int(w) <= 12]
        asked_people = any("Сколько человек" in line for who, line in self.log if who == "agent")
        if not self.slots["people"] and asked_people and len(numbers) == 1:
            self.slots["people"] = numbers[0]
        if self.slots["people"] and self.slots["uses"] and (self.group or "восемнадцать" in bare):
            return self._offer()
        asked_group = any("на пенсии?" in line for who, line in self.log if who == "agent")
        if self.slots["people"] and self.slots["uses"] and asked_group:
            return self._offer()  # the customer does not want to name a group: do not insist
        return self._question()

    def _offer(self):
        s = self.slots
        if not (s["people"] and s["uses"]):
            self.state = "needs"
            return self._question()
        need = estimate_need(s["people"], s["uses"])
        self.options = recommend(s["address"], need, s["budget"])
        if not self.options:
            cheapest = min(TARIFFS[i]["price"] for i in HOUSES[s["address"]])
            self.state, s["budget"] = "needs", None
            return f"В этом бюджете вариантов нет, самый дешёвый — {cheapest} ₽. Показать его?"
        self.state, self.tried = "choose", []
        self._event("offer", tariffs=[t["id"] for t in self.options])
        names = " Или ".join(f"{n}: «{t['name']}», {price(t)}." for n, t in
                            zip(("Первый", "второй"), self.options))
        warn = "" if self.options[0]["speed"] >= need else " Это меньше расчётной потребности, быстрее здесь нет."
        return f"{names} Входят {self.options[0]['extras']}.{warn} {self._explain()}"

    def _compare(self):
        t = TARIFFS.get(self.slots["tariff"]) or self.options[0]
        if not t["promo"]:
            return f"«{t['name']}» стоит {price(t)} в месяц, точную цену для дома подтвердит менеджер. {self._question()}"
        self._open("Цена после окончания акции")
        other = next((TARIFFS[i] for i in HOUSES[self.slots["address"]]
                      if not TARIFFS[i]["promo"] and TARIFFS[i]["speed"] >= min(t["speed"], 400)), None)
        alt = (f" Для сравнения: «{other['name']}» из обычной линейки — {price(other)}, там {other['extras']}."
               if other else "")
        return (f"Честно: цену после акции SkyNet на сайте не пишет, я записал этот вопрос менеджеру. "
                f"Сейчас «{t['name']}» — {price(t)}.{alt} {self._question()}")

    def _open(self, question):
        if question not in self.open_questions:
            self.open_questions.append(question)

    def _on_choose(self, text):
        t = nlu.norm(text)
        idx = 1 if ("втор" in t and len(self.options) > 1) else 0 if ("перв" in t or nlu.yes(text)) else None
        if idx is None:
            return self._leave(text) if nlu.no(text) else self._question()
        tariff = self.options[idx]
        self.slots["tariff"] = tariff["id"]
        msg = f"«{tariff['name']}», {price(tariff)} в месяц."
        if tariff["promo"]:
            self._open("Цена после окончания акции")
            msg += " Это акция; цену после неё на сайте не пишут, спросим менеджера."
        if tariff.get("deposit"):
            msg += f" Для активации нужно внести {tariff['deposit']} ₽."
        if tariff.get("until"):
            msg += f" Акция открыта до {'.'.join(reversed(tariff['until'].split('-')))}."
        self.state = "router"
        return f"{msg} {self._question()}"

    def _on_router(self, text):
        kind = nlu.router(text)
        if not kind:
            return self._question()
        speed = TARIFFS[self.slots["tariff"]]["speed"]
        self.slots["router"] = kind
        self.state, self.pending_router = "confirm", False
        if kind == "slow" and speed > 100:
            self._event("bottleneck")
            self.pending_router = True
            image = DOMAINS[self.domain]["router"]
            return (f"Ваш роутер пропустит только 100 из {speed}: {image}. Предлагаю Cudy WR3000 из каталога SkyNet. "
                    + self._question())
        if kind in ("old", "unknown"):
            self._open("Проверить порты и Wi-Fi роутера клиента")
            return "По этим данным не могу честно сказать, потянет ли роутер: проверит мастер. " + self._question()
        word = "Для 100 мегабит ваш роутер подходит. " if speed <= 100 else "По портам роутер подходит, по Wi-Fi скорость бывает ниже. "
        return word + self._question()

    def _on_confirm(self, text):
        t = nlu.norm(text)
        without = any(w in t for w in ("без роутер", "роутер не", "свой оставлю"))
        if without or nlu.yes(text):
            self.slots["add_router"] = self.pending_router and not without
            return self._finish("connect")
        return self._leave(text) if nlu.no(text) else self._question()

    def _on_check(self, text):
        if nlu.yes(text):
            return self._finish("check")
        return self._leave(text) if nlu.no(text) else self._question()

    def _finish(self, kind):
        s = self.slots
        t = TARIFFS.get(s["tariff"]) if kind == "connect" else None
        draft = self.group == "teen"
        title = "Проверка технической возможности" if kind == "check" else "Подключение"
        self.order = {
            "id": f"SN-{next(ORDER_NUMBERS):05d}",
            "type": f"Черновик, ждёт взрослого: {title.lower()}" if draft else title,
            "channel": "телефон" if self.channel == "phone" else "чат на сайте",
            "address": s["pretty"], "tariff": t["name"] if t else None,
            "price": f"{price(t)}/мес" if t else None,
            "router": f"{CATALOG['router']['name']}, {CATALOG['router']['price']} ₽" if s["add_router"] else None,
            "people": s["people"], "uses": sorted(s["uses"]),
            "open_questions": (self.open_questions if kind == "connect" else ["Есть ли техническая возможность"])
            + (["Согласие и участие родителя"] if draft else []),
            "source": t["url"] if t else None, "checked": CATALOG["checked"],
        }
        self.state = "done"
        self._event("order", type=kind)
        if draft:
            return f"Сохранил черновик номер {self.order['id']}. Покажите его родителям: оформить может только взрослый."
        return f"Готово, номер заявки {self.order['id']}. Менеджер увидит всё, что мы обсудили."

    def _leave(self, text):
        self._event("left", reason="дорого" if "дорог" in nlu.norm(text) else "не готов", quote=text)
        self.state = "left"
        return "Хорошо, ничего не оформляю. Если вернётесь, подберём заново."
