import type { Status, Task } from "../lib/api";

const REPORT_NAMES: Record<string, string> = {
  rentals: "Weekly rentals",
  repairs: "Workshop repairs",
  late_returns: "Late returns",
};

const STATUS_TEXT: Record<Status, string> = {
  queued: "In the queue",
  running: "Running",
  waiting_approval: "Waiting for you",
  approved: "Approved",
  rejected: "Rejected",
  failed: "Failed",
};

// How far along the track each status is: queue, work, hold, done.
const POSITION: Record<Status, number> = {
  queued: 0,
  running: 1,
  failed: 1,
  waiting_approval: 2,
  approved: 3,
  rejected: 3,
};

export function TaskCard(props: {
  task: Task;
  onDecide: (action: "approve" | "reject") => void;
}) {
  const { task, onDecide } = props;
  const retrying = task.status === "queued" && task.attempts > 0;

  return (
    <article className={task.status}>
      <div className="title">
        <h3>
          {REPORT_NAMES[task.report]} <span>#{task.id}</span>
        </h3>
        <p className="status">
          {retrying ? `Trying again, ${task.attempts} of 3 failed` : STATUS_TEXT[task.status]}
        </p>
      </div>

      <ol className="track" aria-hidden="true">
        {["Queue", "Work", "Hold", "Done"].map((stop, index) => (
          <li
            key={stop}
            className={
              index < POSITION[task.status] ? "past" : index === POSITION[task.status] ? "here" : ""
            }
          >
            {stop}
          </li>
        ))}
      </ol>

      {task.result && <Report result={task.result} />}

      {task.status === "waiting_approval" && (
        <div className="decision">
          <button className="primary" onClick={() => onDecide("approve")}>
            Approve <span className="hidden">task {task.id}</span>
          </button>
          <button onClick={() => onDecide("reject")}>
            Reject <span className="hidden">task {task.id}</span>
          </button>
        </div>
      )}

      <details>
        <summary>History</summary>
        <ol>
          {task.events.map((event, index) => (
            <li key={index}>
              <time>{new Date(event.at * 1000).toLocaleTimeString("en-GB")}</time> {event.message}
            </li>
          ))}
        </ol>
      </details>
    </article>
  );
}

function Report({ result }: { result: NonNullable<Task["result"]> }) {
  const highest = Math.max(...result.values);
  return (
    <div className="report">
      <p>
        <strong>{result.total}</strong> this week, busiest on {result.best_day}
      </p>
      <ul>
        {result.values.map((value, index) => (
          <li key={index}>
            <span className="value">{value}</span>
            <span className="bar" style={{ height: `${(value / highest) * 3}rem` }} />
            {result.days[index]}
          </li>
        ))}
      </ul>
    </div>
  );
}
