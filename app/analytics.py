"""Сводка для руководителя и психолога: где не понимают, где уходят, что узнал агент."""
from collections import Counter

from .knowledge import GROUPS


def summary(sessions, knowledge):
    ev = [(sid, e) for sid, s in sessions.items() for e in s.events]
    reached = lambda kind: len({sid for sid, e in ev if e["kind"] == kind})
    return {
        "sessions": sum(1 for s in sessions.values() if s.log),
        "funnel": {"Получили подбор": reached("offer"), "Оставили заявку или черновик": reached("order"), "Ушли": reached("left")},
        "bottlenecks": reached("bottleneck"),
        "confused": Counter(f"{e['domain']} · {GROUPS.get(e['group'], 'группа не указана')}"
                            for _, e in ev if e["kind"] == "confused").most_common(),
        "left": [{"session": sid, "reason": e["reason"], "step": e["state"], "quote": e["quote"]}
                 for sid, e in ev if e["kind"] == "left"],
        "orders": [s.order for s in sessions.values() if s.order],
        "knowledge": knowledge.table(),
        "review": knowledge.data["review"],
        "dialogs": {sid: s.log for sid, s in sessions.items() if s.log},
    }
