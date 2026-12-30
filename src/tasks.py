"""The queue rules. Every change to a task is one SQL statement in this file.

`db` is a Cloudflare D1 database. `now` is the current time in whole seconds; it is
always passed in, so the tests can move the clock.
"""

import json

MAX_ATTEMPTS = 3
LEASE_SECONDS = 60  # how long a worker may hold a task
STALE_SECONDS = 300  # a queued task older than this lost its message
KEEP_SECONDS = 24 * 60 * 60  # the demo forgets a task after one day
MAX_TASKS_PER_DAY = 200  # keeps the public demo inside the free plan


async def query(db, sql, *values):
    """Run one statement and return its rows as a list of dicts."""
    answer = await db.prepare(sql).bind(*values).run()
    rows = answer.results
    # Some versions of the Workers SDK hand over a JavaScript list instead of a Python one.
    return rows if isinstance(rows, list) else rows.to_py()


async def add_event(db, task_id, message, now):
    await query(
        db,
        "INSERT INTO events (task_id, at, message) VALUES (?, ?, ?)",
        task_id, now, message,
    )


async def create(db, report, failures, now):
    """Save a new task. Returns its id, or None when the demo is full for today."""
    rows = await query(
        db,
        """INSERT INTO tasks (report, failures, created_at, updated_at)
           SELECT ?, ?, ?, ?
           WHERE (SELECT COUNT(*) FROM tasks WHERE created_at > ?) < ?
           RETURNING id""",
        report, failures, now, now, now - KEEP_SECONDS, MAX_TASKS_PER_DAY,
    )
    if not rows:
        return None
    await add_event(db, rows[0]["id"], "Added to the queue", now)
    return rows[0]["id"]


async def claim(db, task_id, now):
    """Lock a task for one worker. Returns the task, or None if it is not free.

    Checking and locking happen in the same UPDATE. If two workers get here together,
    the database runs one first, and the second no longer finds a free task.
    """
    rows = await query(
        db,
        """UPDATE tasks
           SET status = 'running', attempts = attempts + 1, lease_until = ?, updated_at = ?
           WHERE id = ? AND attempts < ?
             AND (status = 'queued' OR (status = 'running' AND lease_until < ?))
           RETURNING *""",
        now + LEASE_SECONDS, now, task_id, MAX_ATTEMPTS, now,
    )
    if not rows:
        return None
    await add_event(db, task_id, f"Attempt {rows[0]['attempts']} started", now)
    return rows[0]


async def finish(db, task, result, now):
    """Save the result and stop at the hold point: a person decides what comes next.

    `attempts` must still be the number this worker claimed. If the worker was so slow
    that another one took over, the number moved on and the late result is ignored.
    """
    rows = await query(
        db,
        """UPDATE tasks SET status = 'waiting_approval', result = ?, updated_at = ?
           WHERE id = ? AND status = 'running' AND attempts = ?
           RETURNING id""",
        json.dumps(result), now, task["id"], task["attempts"],
    )
    if rows:
        await add_event(db, task["id"], "Report ready, waiting for a person", now)
    return bool(rows)


async def fail(db, task, error, now):
    """Record a failed attempt. Returns True when the task should be tried again."""
    try_again = task["attempts"] < MAX_ATTEMPTS
    rows = await query(
        db,
        """UPDATE tasks SET status = ?, updated_at = ?
           WHERE id = ? AND status = 'running' AND attempts = ?
           RETURNING id""",
        "queued" if try_again else "failed", now, task["id"], task["attempts"],
    )
    if not rows:
        return False
    await add_event(db, task["id"], f"Attempt {task['attempts']} failed: {error}", now)
    if not try_again:
        await add_event(db, task["id"], "Gave up after the last attempt", now)
    return try_again


async def decide(db, task_id, approved, now):
    """Approve or reject. Returns False if the task is not waiting for a decision."""
    status = "approved" if approved else "rejected"
    rows = await query(
        db,
        """UPDATE tasks SET status = ?, updated_at = ?
           WHERE id = ? AND status = 'waiting_approval'
           RETURNING id""",
        status, now, task_id,
    )
    if rows:
        await add_event(db, task_id, f"{status.capitalize()} by a person", now)
    return bool(rows)


async def latest(db, limit=12):
    """The newest tasks, each with its history, as one JSON text for the panel.

    The database writes the JSON. Building it from rows in Python worked too, but cost
    more CPU time, and the free plan allows only 10 ms per request.
    """
    rows = await query(
        db,
        """SELECT json_group_array(json_object(
             'id', id, 'report', report, 'status', status, 'attempts', attempts,
             'updated_at', updated_at, 'result', json(result),
             'events', (SELECT json_group_array(json_object('at', at, 'message', message))
                        FROM (SELECT at, message FROM events WHERE task_id = task.id ORDER BY id))
           )) AS json
           FROM (SELECT * FROM tasks ORDER BY id DESC LIMIT ?) AS task""",
        limit,
    )
    return rows[0]["json"]


async def sweep(db, now):
    """The safety net. Returns the ids that need a new message in the queue."""
    await query(db, "DELETE FROM tasks WHERE created_at < ?", now - KEEP_SECONDS)

    # Workers that died on the last attempt never reported back.
    dead = await query(
        db,
        """UPDATE tasks SET status = 'failed', updated_at = ?
           WHERE status = 'running' AND lease_until < ? AND attempts >= ?
           RETURNING id""",
        now, now, MAX_ATTEMPTS,
    )
    for task in dead:
        await add_event(db, task["id"], "Gave up: the worker stopped answering", now)

    # Workers that died earlier, and tasks whose message was lost.
    stuck = await query(
        db,
        """SELECT id FROM tasks
           WHERE (status = 'running' AND lease_until < ?)
              OR (status = 'queued' AND updated_at < ?)""",
        now, now - STALE_SECONDS,
    )
    return [task["id"] for task in stuck]
