export type Status =
  | "queued"
  | "running"
  | "waiting_approval"
  | "approved"
  | "rejected"
  | "failed";

export type Task = {
  id: number;
  report: string;
  status: Status;
  attempts: number;
  updated_at: number;
  result: {
    title: string;
    days: string[];
    values: number[];
    total: number;
    best_day: string;
  } | null;
  events: { at: number; message: string }[];
};

async function send(path: string, options?: RequestInit) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

export function listTasks(): Promise<{ tasks: Task[]; now: number }> {
  return send("/api/tasks");
}

export function addTask(report: string, failures: number) {
  return send("/api/tasks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ report, failures }),
  });
}

export function decide(id: number, action: "approve" | "reject") {
  return send(`/api/tasks/${id}/${action}`, { method: "POST" });
}
