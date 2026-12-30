import asyncio
import json
import threading

import tasks
from conftest import FakeD1

NOW = 1_000_000


def run(coroutine):
    return asyncio.run(coroutine)


def latest(db):
    return json.loads(run(tasks.latest(db)))


def get(db, task_id):
    return next(task for task in latest(db) if task["id"] == task_id)


def new_task(db, now=NOW):
    return run(tasks.create(db, "rentals", 0, now))


def test_happy_path_stops_for_a_person(db):
    task = run(tasks.claim(db, new_task(db), NOW))
    assert run(tasks.finish(db, task, {"total": 1}, NOW))
    assert get(db, task["id"])["status"] == "waiting_approval"

    assert run(tasks.decide(db, task["id"], True, NOW))
    assert get(db, task["id"])["status"] == "approved"
    assert [event["message"] for event in get(db, task["id"])["events"]] == [
        "Added to the queue",
        "Attempt 1 started",
        "Report ready, waiting for a person",
        "Approved by a person",
    ]


def test_twenty_workers_only_one_gets_the_task(tmp_path):
    path = tmp_path / "queue.db"
    first = FakeD1(path)
    first.create_tables()
    task_id = new_task(first)
    winners, ready = [], threading.Barrier(20)

    def worker():
        db = FakeD1(path)  # every worker has its own connection
        ready.wait()
        if run(tasks.claim(db, task_id, NOW)):
            winners.append(1)

    threads = [threading.Thread(target=worker) for _ in range(20)]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    assert len(winners) == 1
    assert get(first, task_id)["attempts"] == 1


def test_a_failed_task_is_tried_three_times(db):
    task_id = new_task(db)
    for expected in (True, True, False):
        task = run(tasks.claim(db, task_id, NOW))
        assert run(tasks.fail(db, task, "boom", NOW)) is expected
    assert get(db, task_id)["status"] == "failed"
    assert run(tasks.claim(db, task_id, NOW)) is None


def test_a_dead_worker_loses_the_task_after_the_lease(db):
    task_id = new_task(db)
    slow = run(tasks.claim(db, task_id, NOW))
    assert run(tasks.claim(db, task_id, NOW + 30)) is None

    later = NOW + tasks.LEASE_SECONDS + 1
    fresh = run(tasks.claim(db, task_id, later))
    assert fresh["attempts"] == 2

    # The first worker wakes up. Nothing it says counts any more.
    assert not run(tasks.finish(db, slow, {"total": 0}, later))
    assert not run(tasks.fail(db, slow, "late", later))
    assert get(db, task_id)["status"] == "running"
    assert run(tasks.finish(db, fresh, {"total": 5}, later))
    assert get(db, task_id)["result"] == {"total": 5}


def test_only_a_waiting_task_can_be_decided(db):
    task_id = new_task(db)
    assert not run(tasks.decide(db, task_id, True, NOW))
    run(tasks.finish(db, run(tasks.claim(db, task_id, NOW)), {}, NOW))
    assert run(tasks.decide(db, task_id, False, NOW))
    assert not run(tasks.decide(db, task_id, True, NOW))  # the first decision stays
    assert get(db, task_id)["status"] == "rejected"


def test_sweep_finds_stuck_tasks_and_leaves_the_others(db):
    crashed = new_task(db)
    run(tasks.claim(db, crashed, NOW))
    lost = new_task(db)
    later = NOW + tasks.STALE_SECONDS + 1
    recent = new_task(db, later)
    waiting = new_task(db)
    run(tasks.finish(db, run(tasks.claim(db, waiting, NOW)), {}, NOW))

    assert run(tasks.sweep(db, later)) == [crashed, lost]
    assert get(db, recent)["status"] == "queued"
    assert get(db, waiting)["status"] == "waiting_approval"


def test_sweep_gives_up_when_the_last_attempt_died(db):
    task_id = new_task(db)
    clock = NOW
    for _ in range(tasks.MAX_ATTEMPTS):
        assert run(tasks.claim(db, task_id, clock))
        clock += tasks.LEASE_SECONDS + 1
    assert run(tasks.sweep(db, clock)) == []
    assert get(db, task_id)["status"] == "failed"


def test_sweep_deletes_old_tasks_with_their_history(db):
    new_task(db)
    run(tasks.sweep(db, NOW + tasks.KEEP_SECONDS + 1))
    assert latest(db) == []
    assert run(tasks.query(db, "SELECT * FROM events WHERE id > ?", 0)) == []


def test_the_demo_stops_accepting_tasks_when_full(db, monkeypatch):
    monkeypatch.setattr(tasks, "MAX_TASKS_PER_DAY", 2)
    assert new_task(db) and new_task(db)
    assert new_task(db) is None
