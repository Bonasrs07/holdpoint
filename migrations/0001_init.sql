-- One row per task. This table is the queue: the row says what is true.
CREATE TABLE tasks (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  report      TEXT    NOT NULL,
  failures    INTEGER NOT NULL DEFAULT 0,   -- demo only: how many attempts must fail
  status      TEXT    NOT NULL DEFAULT 'queued' CHECK (status IN
              ('queued', 'running', 'waiting_approval', 'approved', 'rejected', 'failed')),
  attempts    INTEGER NOT NULL DEFAULT 0,
  lease_until INTEGER NOT NULL DEFAULT 0,   -- a running task is locked until this second
  result      TEXT,                         -- the report, as JSON
  created_at  INTEGER NOT NULL,
  updated_at  INTEGER NOT NULL
);

CREATE INDEX tasks_by_date ON tasks (created_at);

-- The history the panel shows for each task.
CREATE TABLE events (
  id      INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id INTEGER NOT NULL REFERENCES tasks (id) ON DELETE CASCADE,
  at      INTEGER NOT NULL,
  message TEXT    NOT NULL
);

CREATE INDEX events_by_task ON events (task_id);
