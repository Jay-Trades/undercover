import type { Text } from "./api";
import { never, usePolling } from "./usePolling";

function InstructionsPanel({
  title,
  url,
}: Readonly<{ title: string; url: string }>) {
  const { data } = usePolling<Text>(url, never);
  return (
    <div className="panel spaced">
      <h2>{title}</h2>
      {data ? <pre className="instructions">{data.text}</pre> : <p>Loading</p>}
    </div>
  );
}

export function Instructions() {
  return (
    <section>
      <h1>The agent&apos;s instructions</h1>
      <p className="meta">
        Read only. These are the instructions the agent works from.
      </p>
      <InstructionsPanel
        title="Running the queue"
        url="/api/instructions/queue"
      />
      <InstructionsPanel
        title="Working a claim"
        url="/api/instructions/claim"
      />
    </section>
  );
}
