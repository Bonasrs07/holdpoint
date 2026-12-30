"use client";

import { useCallback, useEffect, useState } from "react";
import { addTask, decide, listTasks, type Task } from "../lib/api";
import { TaskCard } from "./TaskCard";

const REPORTS = [
  ["rentals", "Weekly rentals"],
  ["repairs", "Workshop repairs"],
  ["late_returns", "Late returns"],
];

const FAILURES = [
  ["0", "Works the first time"],
  ["1", "Fails once, then works"],
  ["3", "Fails every time"],
];

export function Panel() {
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [busy, setBusy] = useState(false); // is a task about to change by itself?
  const [problem, setProblem] = useState("");

  const refresh = useCallback(async () => {
    try {
      const { tasks, now } = await listTasks();
      setTasks(tasks);
      setBusy(
        tasks.some(
          (task) =>
            (task.status === "queued" || task.status === "running") && now - task.updated_at < 120,
        ),
      );
      setProblem("");
    } catch {
      setProblem("The queue did not answer. Trying again in a moment.");
    }
  }, []);

  // Ask often while the worker is busy, and rarely while nothing moves.
  useEffect(() => {
    refresh();
    const timer = setInterval(() => document.hidden || refresh(), busy ? 2000 : 30000);
    return () => clearInterval(timer);
  }, [refresh, busy]);

  async function act(change: () => Promise<unknown>) {
    try {
      await change();
      await refresh();
    } catch (error) {
      await refresh();
      setProblem((error as Error).message);
    }
  }

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    act(() => addTask(String(form.get("report")), Number(form.get("failures"))));
  }

  return (
    <main>
      <form onSubmit={submit}>
        <h2>Add a task</h2>
        <Choices legend="Report" name="report" options={REPORTS} />
        <Choices legend="What the worker will run into" name="failures" options={FAILURES} />
        <button className="primary">Add to the queue</button>
      </form>

      <section aria-label="Tasks">
        <p className="problem" role="status">
          {problem}
        </p>
        {tasks === null && !problem && <p className="empty">Loading the queue.</p>}
        {tasks?.length === 0 && (
          <p className="empty">The queue is empty. Add a task to watch the worker take it.</p>
        )}
        {tasks?.map((task) => (
          <TaskCard key={task.id} task={task} onDecide={(action) => act(() => decide(task.id, action))} />
        ))}
      </section>
    </main>
  );
}

function Choices(props: { legend: string; name: string; options: string[][] }) {
  return (
    <fieldset>
      <legend>{props.legend}</legend>
      {props.options.map(([value, label], index) => (
        <label key={value}>
          <input type="radio" name={props.name} value={value} defaultChecked={index === 0} />
          {label}
        </label>
      ))}
    </fieldset>
  );
}
