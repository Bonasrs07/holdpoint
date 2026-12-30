import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { Panel } from "../app/Panel";

const REPORT = {
  title: "Weekly rentals",
  days: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
  values: [1, 2, 3, 4, 5, 9, 6],
  total: 30,
  best_day: "Sat",
};

// A tiny server: it keeps the tasks and remembers what the panel sent.
let tasks: Record<string, unknown>[];
let sent: { url: string; body: unknown }[];

function task(id: number, status: string, extra = {}) {
  return { id, report: "rentals", status, attempts: 1, updated_at: 100, result: null, events: [], ...extra };
}

beforeEach(() => {
  tasks = [];
  sent = [];
  vi.stubGlobal("fetch", async (url: string, options?: RequestInit) => {
    if (options?.method !== "POST") return Response.json({ tasks, now: 100 });
    sent.push({ url, body: options.body ? JSON.parse(String(options.body)) : null });
    if (url === "/api/tasks") tasks = [task(1, "queued", { attempts: 0 })];
    else if (tasks[0].status !== "waiting_approval")
      return Response.json({ error: "This task is not waiting for approval" }, { status: 409 });
    else tasks = [{ ...tasks[0], status: url.endsWith("approve") ? "approved" : "rejected" }];
    return Response.json({ ok: true });
  });
});

test("adds the chosen task and shows it in the queue", async () => {
  render(<Panel />);
  await screen.findByText(/The queue is empty/);
  await userEvent.click(screen.getByLabelText("Late returns"));
  await userEvent.click(screen.getByLabelText("Fails every time"));
  await userEvent.click(screen.getByRole("button", { name: "Add to the queue" }));

  await screen.findByText("In the queue");
  expect(sent).toEqual([{ url: "/api/tasks", body: { report: "late_returns", failures: 3 } }]);
});

test("a waiting task shows its report and can be approved once", async () => {
  tasks = [task(7, "waiting_approval", { result: REPORT })];
  render(<Panel />);
  await userEvent.click(await screen.findByRole("button", { name: "Approve task 7" }));

  await screen.findByText("Approved");
  expect(screen.getByText(/busiest on Sat/)).toBeTruthy();
  expect(sent[0].url).toBe("/api/tasks/7/approve");
  expect(screen.queryByRole("button", { name: /Approve/ })).toBeNull();
});

test("tells the person when someone else decided first", async () => {
  tasks = [task(7, "waiting_approval", { result: REPORT })];
  render(<Panel />);
  const reject = await screen.findByRole("button", { name: "Reject task 7" });
  tasks = [task(7, "approved", { result: REPORT })];
  await userEvent.click(reject);
  await screen.findByText("This task is not waiting for approval");
});

test("says so when the queue does not answer", async () => {
  vi.stubGlobal("fetch", () => Promise.reject(new Error("offline")));
  render(<Panel />);
  await waitFor(() => expect(screen.getByRole("status").textContent).toMatch(/did not answer/));
});

test("a failed attempt reads as a retry, not as a new task", async () => {
  tasks = [task(3, "queued", { attempts: 1 })];
  render(<Panel />);
  await screen.findByText("Trying again, 1 of 3 failed");
});
