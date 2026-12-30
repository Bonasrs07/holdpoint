"""The sample job: a report for Larkspur Bikes, a bike rental shop that does not exist."""

import random

REPORTS = {
    "rentals": "Weekly rentals",
    "repairs": "Workshop repairs",
    "late_returns": "Late returns",
}
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def build_report(kind, task_id):
    """Invent seven numbers and summarize them.

    The task id is the random seed, so the same task always gives the same report,
    even when it runs again after a failure.
    """
    dice = random.Random(task_id)
    values = [dice.randint(5, 40) for _ in DAYS]
    best = values.index(max(values))
    return {
        "title": REPORTS[kind],
        "days": DAYS,
        "values": values,
        "total": sum(values),
        "best_day": DAYS[best],
    }
