"""Small stand-ins for Cloudflare, so the tests run with plain Python and SQLite.

D1 is SQLite underneath, so the SQL in src/tasks.py runs here for real.
"""

import json
import pathlib
import sqlite3
import sys
import types

import pytest

ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))


class FakeD1:
    """The three calls of D1 that the project uses: prepare, bind and run."""

    def __init__(self, path=":memory:"):
        self.sqlite = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.sqlite.row_factory = sqlite3.Row
        self.sqlite.execute("PRAGMA foreign_keys = ON")  # D1 has this on by default

    def create_tables(self):
        self.sqlite.executescript((ROOT / "migrations/0001_init.sql").read_text())

    def prepare(self, sql):
        return FakeStatement(self.sqlite, sql)


class FakeStatement:
    def __init__(self, sqlite, sql, values=()):
        self.sqlite, self.sql, self.values = sqlite, sql, values

    def bind(self, *values):
        return FakeStatement(self.sqlite, self.sql, values)

    async def run(self):
        rows = self.sqlite.execute(self.sql, self.values).fetchall()
        return types.SimpleNamespace(results=[dict(row) for row in rows])


class FakeResponse:
    def __init__(self, body, status=200, headers=None):
        self.data, self.status = json.loads(body), status

    @staticmethod
    def json(data, status=200):
        return FakeResponse(json.dumps(data), status)


class FakeEntrypoint:
    def __init__(self, env):
        self.env = env


# src/entry.py imports `workers`, which only exists inside Cloudflare.
sys.modules["workers"] = types.SimpleNamespace(
    Response=FakeResponse, WorkerEntrypoint=FakeEntrypoint
)


@pytest.fixture
def db():
    database = FakeD1()
    database.create_tables()
    return database
