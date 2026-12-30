from report import REPORTS, build_report


def test_same_task_gives_the_same_report():
    assert build_report("rentals", 7) == build_report("rentals", 7)


def test_total_and_best_day_match_the_values():
    for kind in REPORTS:
        report = build_report(kind, 42)
        assert report["total"] == sum(report["values"])
        assert max(report["values"]) == report["values"][report["days"].index(report["best_day"])]
