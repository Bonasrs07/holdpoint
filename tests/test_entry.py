"""The Worker from the outside: a request comes in, messages go through the queue."""

import asyncio
import types

import pytest

import entry


class FakeQueue:
    def __init__(self):
        self.sent = []

    async def send(self, body):
        self.sent.append(body)


class FakeMessage:
    def __init__(self, body):
        self.body, self.outcome = body, None

    def ack(self):
        self.outcome = "ack"

    def retry(self, delaySeconds):
        self.outcome = f"retry in {delaySeconds}s"


@pytest.fixture
def worker(db, monkeypatch):
    async def no_wait(seconds):
        pass

    monkeypatch.setattr(entry.asyncio, "sleep", no_wait)
    return entry.Default(types.SimpleNamespace(DB=db, QUEUE=FakeQueue()))


def call(worker, method, path, body=None):
    async def read_body():
        if body is None:
            raise ValueError("no JSON")
        return body

    request = types.SimpleNamespace(
        method=method, url="https://demo.example" + path, json=read_body
    )
    return asyncio.run(worker.fetch(request))


def deliver(worker):
    """Hand the oldest message to the worker, like Cloudflare Queues does."""
    message = FakeMessage(worker.env.QUEUE.sent[0])
    asyncio.run(worker.queue(types.SimpleNamespace(messages=[message])))
    return message.outcome


def first_task(worker):
    return call(worker, "GET", "/api/tasks").data["tasks"][0]


def test_create_run_and_approve(worker):
    created = call(worker, "POST", "/api/tasks", {"report": "rentals", "failures": 0})
    assert created.status == 201
    assert deliver(worker) == "ack"
    assert first_task(worker)["status"] == "waiting_approval"
    assert first_task(worker)["result"]["title"] == "Weekly rentals"

    path = f"/api/tasks/{created.data['id']}/approve"
    assert call(worker, "POST", path).status == 200
    assert call(worker, "POST", path).status == 409
    assert first_task(worker)["status"] == "approved"


def test_one_failure_then_success(worker):
    call(worker, "POST", "/api/tasks", {"report": "repairs", "failures": 1})
    assert deliver(worker) == "retry in 5s"
    assert first_task(worker)["status"] == "queued"
    assert deliver(worker) == "ack"
    assert first_task(worker)["status"] == "waiting_approval"


def test_gives_up_after_three_failures(worker):
    call(worker, "POST", "/api/tasks", {"report": "repairs", "failures": 3})
    assert [deliver(worker) for _ in range(3)] == ["retry in 5s", "retry in 15s", "ack"]
    assert first_task(worker)["status"] == "failed"


def test_the_same_message_twice_runs_the_task_once(worker):
    call(worker, "POST", "/api/tasks", {"report": "rentals", "failures": 0})
    deliver(worker)
    assert deliver(worker) == "ack"
    assert first_task(worker)["attempts"] == 1


@pytest.mark.parametrize("body", [
    None,
    [],
    {},
    {"report": "rentals"},
    {"report": "my own text", "failures": 0},
    {"report": "rentals", "failures": 99},
    {"report": ["rentals"], "failures": 0},
    {"report": "rentals", "failures": "many"},
])
def test_only_the_fixed_choices_are_accepted(worker, body):
    assert call(worker, "POST", "/api/tasks", body).status == 400
    assert worker.env.QUEUE.sent == []


@pytest.mark.parametrize("method, path", [
    ("GET", "/api/nothing"),
    ("DELETE", "/api/tasks"),
    ("POST", "/api/tasks/1/delete"),
    ("POST", "/api/tasks/abc/approve"),
    ("POST", "/api/tasks/99999999999999999999/approve"),
])
def test_unknown_addresses_are_refused(worker, method, path):
    assert call(worker, method, path).status == 404
