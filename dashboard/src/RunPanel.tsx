import type { Run } from "./api";
import { time, TODO_LABELS } from "./format";
import { runDelay, usePolling } from "./usePolling";

/** The latest queue run: its cap, its to-do list and, once finished, its summary. */
export function RunPanel() {
  const { data: run } = usePolling<Run>("/api/runs/latest", runDelay);
  if (!run)
    return (
      <section className="panel spaced">
        <h2>Current run</h2>
        <p>No runs yet.</p>
      </section>
    );

  return (
    <section className="panel spaced">
      <h2>{run.finished_at ? "Last run" : "Current run"}</h2>
      <p className="meta">
        Started at <span className="mono">{time(run.started_at)}</span>,{" "}
        {run.cap === null ? "no cap" : `capped at ${String(run.cap)} claims`}
      </p>
      {run.todos.length === 0 ? (
        <p>The agent is planning its to-do list.</p>
      ) : (
        <ul className="todos">
          {run.todos.map((todo) => (
            <li key={todo.text} className={`todo-${todo.status}`}>
              <span>{todo.text}</span>
              <span className="meta">{TODO_LABELS[todo.status]}</span>
            </li>
          ))}
        </ul>
      )}
      {run.summary && <p className="summary">{run.summary}</p>}
    </section>
  );
}
