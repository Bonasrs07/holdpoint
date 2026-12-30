"""The Cloudflare side: HTTP requests, queue messages and the timer all arrive here."""

import asyncio
import re
import time

import tasks
from report import REPORTS, build_report
from workers import Response, WorkerEntrypoint

RETRY_DELAYS = {1: 5, 2: 15}  # seconds to wait after attempt 1 and after attempt 2


def now():
    return int(time.time())


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        """The API behind the panel. Files of the panel are served before this runs."""
        path = request.url.split("?")[0].split("/", 3)[3].strip("/").split("/")
        db = self.env.DB

        if request.method == "GET" and path == ["api", "tasks"]:
            body = f'{{"now": {now()}, "tasks": {await tasks.latest(db)}}}'
            return Response(body, headers={"Content-Type": "application/json"})

        if request.method == "POST" and path == ["api", "tasks"]:
            return await self.create_task(request)

        # /api/tasks/12/approve and /api/tasks/12/reject
        if request.method == "POST" and len(path) == 4 and path[:2] == ["api", "tasks"]:
            task_id, action = path[2], path[3]
            if re.fullmatch("[0-9]{1,9}", task_id) and action in ("approve", "reject"):
                if await tasks.decide(db, int(task_id), action == "approve", now()):
                    return Response.json({"ok": True})
                return Response.json({"error": "This task is not waiting for approval"}, status=409)

        return Response.json({"error": "Not found"}, status=404)

    async def create_task(self, request):
        # Only fixed choices, never free text: this panel is public.
        try:
            body = await request.json()
            report, failures = str(body["report"]), int(body["failures"])
        except Exception:
            report, failures = None, None
        if report not in REPORTS or failures not in (0, 1, tasks.MAX_ATTEMPTS):
            return Response.json({"error": "Unknown report or failure option"}, status=400)

        task_id = await tasks.create(self.env.DB, report, failures, now())
        if task_id is None:
            return Response.json({"error": "The demo is full for today"}, status=429)
        await self.env.QUEUE.send(task_id)
        return Response.json({"id": task_id}, status=201)

    async def queue(self, batch, env=None, ctx=None):
        """The worker. Each message is only a task id; the database decides the rest."""
        db = self.env.DB
        for message in batch.messages:
            task = await tasks.claim(db, message.body, now())
            if task is None:
                message.ack()  # finished, or another worker has it
                continue
            try:
                await asyncio.sleep(2)  # pretend the report is slow, so the panel shows it
                if task["attempts"] <= task["failures"]:
                    raise RuntimeError("the shop system did not answer (simulated)")
                await tasks.finish(db, task, build_report(task["report"], task["id"]), now())
                message.ack()
            except Exception as error:
                print(f"task={task['id']} attempt={task['attempts']} error={error}")
                if await tasks.fail(db, task, error, now()):
                    message.retry(delaySeconds=RETRY_DELAYS[task["attempts"]])
                else:
                    message.ack()

    async def scheduled(self, controller, env, ctx):
        """Every five minutes: wake up tasks that got stuck and delete old ones."""
        for task_id in await tasks.sweep(self.env.DB, now()):
            await self.env.QUEUE.send(task_id)
