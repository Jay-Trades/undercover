import type { Text } from "./api";
import { never, usePolling } from "./usePolling";

export function Instructions() {
  const { data } = usePolling<Text>("/api/instructions", never);
  return (
    <section>
      <h1>The agent&apos;s instructions</h1>
      <p className="meta">
        Read only. These are the instructions the agent works from.
      </p>
      <div className="panel">
        {data ? (
          <pre className="instructions">{data.text}</pre>
        ) : (
          <p>Loading</p>
        )}
      </div>
    </section>
  );
}
