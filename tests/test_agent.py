import unittest

from app import nlu
from app.agent import Session, recommend
from app.knowledge import Knowledge


def run(*lines, kb=None):
    s = Session(kb or Knowledge())
    return s, [s.handle(x) for x in lines]


class Groups(unittest.TestCase):
    def test_age_from_own_words(self):
        self.assertEqual(nlu.age_group("Мне пятнадцать лет"), "teen")
        self.assertEqual(nlu.age_group("Мне тридцать четыре"), "adult")
        self.assertEqual(nlu.age_group("Я на пенсии"), "senior")
        self.assertIsNone(nlu.age_group("Лесная, дом восемь"))

    def test_asks_group_once_and_does_not_insist(self):
        s, r = run("Лесная 8", "нас двое смотрим фильмы", "не скажу")
        self.assertIn("на пенсии?", r[1])
        self.assertEqual(s.state, "choose")


class Learning(unittest.TestCase):
    def test_second_senior_gets_proven_comparison(self):
        kb = Knowledge()
        run("Я на пенсии, летом на даче. Лесная 8", "живу одна, смотрю сериалы",
            "будет напор больше, всем хватит сразу", kb=kb)
        s, r = run("Я пенсионерка. Парковая 5", "живу одна, смотрю фильмы", kb=kb)
        self.assertEqual((s.domain, s.source), ("water", "group"))

    def test_not_understood_asks_and_learns_new_comparison(self):
        kb = Knowledge()
        kb.record("senior", "water", True)
        s, r = run("Я на пенсии. Парковая 5", "живу одна, смотрю фильмы", "не понимаю, объясните проще",
                   "я всё время на кухне, пироги пеку", "будет всё готовиться сразу", kb=kb)
        self.assertIn("Что вам ближе", r[2])
        self.assertIn("плита", r[3])
        self.assertIn({"group": "пенсионер", "domain": "кухня и плита", "ok": 1, "bad": 0}, kb.table())

    def test_plain_ok_is_not_proof(self):
        kb = Knowledge()
        run("Я на пенсии. Лесная 8", "живу одна, смотрю фильмы", "понятно", kb=kb)
        self.assertEqual(kb.table(), [])

    def test_unknown_image_goes_to_review_not_to_answers(self):
        kb = Knowledge()
        s, r = run("Мне 40. Лесная 8", "нас двое смотрим фильмы", "не понял", "объясните про рыбалку", kb=kb)
        self.assertNotIn("рыбал", r[3])
        self.assertEqual(len(kb.data["review"]), 1)


class Sales(unittest.TestCase):
    def test_bottleneck_adds_router_with_summary(self):
        s, r = run("Мне 34. Лесная дом восемь", "нас четверо, работаем из дома, созвоны и игры на консоли",
                   "первый", "у меня TL-WR841N", "да, оформляйте")
        self.assertIn("Итак", r[3])
        self.assertIn("Cudy", s.order["router"])

    def test_price_after_promo_is_not_invented(self):
        s, r = run("Мне 34. Лесная 8", "нас двое, созвоны", "а когда акция закончится, сколько будем платить?")
        self.assertIn("не пишет", r[2])
        self.assertIn("T-", r[2])
        self.assertIsNone(s.order)

    def test_teen_gets_draft_only(self):
        s, r = run("Мне 15. Лесная 8", "нас трое, играю в игры", "первый", "гигабитный", "да")
        self.assertTrue(s.order["type"].startswith("Черновик"))

    def test_corrected_address_goes_to_check(self):
        s, r = run("Садовая 18 корпус 1", "Мне 30, нас двое, созвоны",
                   "Ой, корпус не тот: Садовая 18 корпус 2", "да")
        self.assertIn("проверка", s.order["type"].lower())
        self.assertIn("корпус 2", s.order["address"])

    def test_old_router_is_not_guessed(self):
        s, r = run("Мне 30. Лесная 8", "нас двое смотрим фильмы", "первый", "купил в 2015 году", "да")
        self.assertIsNone(s.order["router"])

    def test_refusal_creates_no_order(self):
        s, r = run("Мне 50. Лесная 8", "нас двое смотрим фильмы", "нет, дорого")
        self.assertIsNone(s.order)
        self.assertEqual(s.events[-1]["reason"], "дорого")

    def test_only_available_tariffs(self):
        self.assertNotIn("hochu1000", [t["id"] for t in recommend("садовая 18к1", 900)])

    def test_misheard_street_needs_confirmation(self):
        s, r = run("Ясная 8")
        self.assertIsNone(s.slots["address"])
        s.handle("да")
        self.assertEqual(s.slots["address"], "лесная 8")

    def test_single_number_answers_people_question(self):
        s = Session()
        s.handle("Парковая 5")
        s.handle("чего один смотрю телевизор")
        self.assertEqual(s.slots["people"], 1)

    def test_operator_on_request_without_order(self):
        s, r = run("Лесная 8", "позовите оператора")
        self.assertIn("оператору", r[-1])
        self.assertIsNone(s.order)


if __name__ == "__main__":
    unittest.main()
