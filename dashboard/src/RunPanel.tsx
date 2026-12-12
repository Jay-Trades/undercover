import type { Run } from "./api";
import { time, TODO_LABELS } from "./format";

/** The latest queue run: its cap, its to-do list and, once finished, its summary. */
export function RunPanel({ run }: Readonly<{ run: Run | undefined }>) {
  if (!run)
    return (
      <section className="panel spaced">
        <h2>Current run</h2>
        <p>No runs yet.</p>
      </section>
    );

  const done = run.todos.filter((todo) => todo.status === "completed").length;
  return (
    <section className="panel spaced">
      <div className="run-header">
        <h2>{run.finished_at ? "Last run" : "Current run"}</h2>
        <span className="meta">
          Started at <span className="mono">{time(run.started_at)}</span>,{" "}
          {run.cap === null ? "no cap" : `capped at ${String(run.cap)} claims`}
        </span>
      </div>
      <div className="run-label">
        <h3>To-do list</h3>
        {run.todos.length > 0 && (
          <span className="meta">
            {done} of {run.todos.length} done
          </span>
        )}
      </div>
      {run.todos.length === 0 ? (
        <p>The agent is planning its to-do list.</p>
      ) : (
        <ol className="todos">
          {run.todos.map((todo) => (
            <li key={todo.text} className={`todo-${todo.status}`}>
              <span className="todo-text">{todo.text}</span>
              <span className={`chip chip-todo-${todo.status}`}>
                {TODO_LABELS[todo.status]}
              </span>
            </li>
          ))}
        </ol>
      )}
      {run.summary && (
        <>
          <h3>Summary</h3>
          <p className="summary">{run.summary}</p>
        </>
      )}
    </section>
  );
}
