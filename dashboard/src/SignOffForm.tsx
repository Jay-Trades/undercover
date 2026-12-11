import { useState, type SyntheticEvent } from "react";
import { postJson, type Handler } from "./api";
import { never, usePolling } from "./usePolling";

export function SignOffForm({
  claimId,
  onSignedOff,
}: Readonly<{ claimId: string; onSignedOff: () => void }>) {
  const { data: handlers } = usePolling<Handler[]>("/api/handlers", never);
  const [handlerId, setHandlerId] = useState("");
  const [error, setError] = useState("");
  const allowed = (handlers ?? []).filter(
    (handler) => handler.can_approve_over_limit,
  );

  async function signOff(event: SyntheticEvent): Promise<void> {
    event.preventDefault();
    const response = await postJson(`/api/claims/${claimId}/sign-off`, {
      handler_id: handlerId,
    });
    if (response.ok) {
      onSignedOff();
      return;
    }
    const body = (await response.json()) as { detail: string };
    setError(body.detail);
  }

  return (
    <form className="sign-off" onSubmit={(event) => void signOff(event)}>
      <label>
        Handler
        <select
          value={handlerId}
          required
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
        >
          <option value="">Choose a handler</option>
          {allowed.map((handler) => (
            <option key={handler.handler_id} value={handler.handler_id}>
              {handler.name}
            </option>
          ))}
        </select>
      </label>
      <button type="submit">Sign off payment</button>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
