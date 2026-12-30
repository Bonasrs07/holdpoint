# Holdpoint

**Demo with invented data:** a task queue in Python that retries when a job fails and waits for a person's approval before it finishes.

**[Open the live demo](https://holdpoint-1im.pages.dev)**

![The Holdpoint panel: one task failed after three attempts, another one is waiting for approval](docs/panel.png)

You add a task in the panel. A Python worker takes it, builds a report for Larkspur Bikes (a rental shop that does not exist) and stops. Nothing is done until someone presses **Approve** or **Reject**. You can also ask for a task that fails, to watch it being tried again.

## Run it

You need [Node.js](https://nodejs.org) 22 and [uv](https://docs.astral.sh/uv/). No account and no keys.

```sh
npm run demo
```

Then open http://localhost:8787.

## How it works

```mermaid
flowchart LR
  P[Next.js panel] -->|add, approve, reject| A[Python API]
  A -->|save the task| D[(D1 database)]
  A -->|"task 12 is new"| Q[Cloudflare Queue]
  Q -->|one message at a time| W[Python worker]
  W -->|claim, then save the result| D
  T[Timer, every 5 min] -->|wake up stuck tasks| Q
```

| Part | File |
| --- | --- |
| The queue rules, all the SQL | `src/tasks.py` |
| Requests, messages and the timer | `src/entry.py` |
| The sample job | `src/report.py` |
| Tables | `migrations/0001_init.sql` |
| The panel | `panel/app/` |
| The public address, which passes `/api` to the Worker | `panel/public/_worker.js` |

**Stack:** Python on Cloudflare Workers, Queues, D1 (SQLite) and a Next.js panel exported to plain files.

This demo runs on Cloudflare. For production apps I use Supabase and Vercel.

## Three decisions

**1. The database decides who gets a task, not the queue.** Cloudflare Queues promises to deliver a message *at least* once, so the same message can arrive twice. The worker therefore claims the task with a single `UPDATE ... WHERE status = 'queued' ... RETURNING`. Checking and locking are one step, so when two workers try together only one gets a row back. In Postgres I would do the same with `FOR UPDATE SKIP LOCKED`.

**2. A claim expires, and the attempt number is the key.** If a worker dies, its task would stay "running" forever. So a claim lasts 60 seconds, and then another worker may take the task. If the first worker was only slow and comes back, its answer is ignored, because the attempt number it holds is no longer the current one.

**3. Approval is a state in the database, not a worker that waits.** A person can take hours. The worker saves the report, marks the task `waiting_approval` and is free for the next one. Pressing Approve is one more `UPDATE` that only works from that state, so two people cannot both decide.

## Tests

```sh
npm test
```

- **Queue rules** (`tests/test_tasks.py`): 20 threads fight for the same task and one wins; a dead worker loses its task and its late answer is ignored; three failures and it gives up; the timer finds lost tasks.
- **Worker** (`tests/test_entry.py`): the whole path from request to approval, the same message delivered twice, and bad input.
- **Panel** (`panel/tests/`): adding, approving, retrying, and what it says when the queue does not answer.

The Python tests use SQLite, which is what D1 runs, and small stand-ins for the Cloudflare parts (`tests/conftest.py`).

## Put it on Cloudflare

Everything used here exists on the free plan.

```sh
npx wrangler login
npx wrangler d1 create holdpoint            # copy the id into wrangler.jsonc
npx wrangler queues create holdpoint-tasks
npx wrangler pages project create holdpoint --production-branch main
npm run deploy
```

The Python Worker has no public address of its own. Cloudflare Pages serves the panel and passes `/api` on to it.

## Left out

- **Sign-in.** Anyone who opens the demo can approve. A real one needs to know who decided.
- **Free text.** The demo is public, so it only accepts fixed choices, and at most 200 tasks a day.
- **Priorities and scheduled tasks.** They would be new columns in the same table.
- **History that is saved together with the change.** If a worker dies between the two writes, one history line can be missing. The state of the task is still right.

Built by me with AI coding agents.
