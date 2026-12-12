import { useEffect, useState } from "react";
import { getJson, type ClaimDetail, type ClaimSummary, type Run } from "./api";

export const FAST_MS = 2000;
export const IDLE_MS = 30000;

/** Poll fast while the agent is working a claim, and slowly otherwise. */
export function queueDelay(claims: ClaimSummary[]): number {
  return claims.some((claim) => claim.status === "in_progress")
    ? FAST_MS
    : IDLE_MS;
}

/** Poll fast while the claim is in progress, slowly while it waits, then stop. */
export function claimDelay(detail: ClaimDetail): number | null {
  if (detail.status === "in_progress") return FAST_MS;
  if (detail.status === "waiting") return IDLE_MS;
  return null;
}

/** Poll fast while a run is going, so its to-do list fills in, and slowly after. */
export function runDelay(run: Run): number {
  return run.finished_at ? IDLE_MS : FAST_MS;
}

export function never(): null {
  return null;
}

/**
 * Fetch JSON from a URL, then again after delayFor(data) milliseconds, until
 * delayFor returns null. Pauses while the tab is hidden, and fetches at once
 * when it's shown again. A null URL fetches nothing.
 */
export function usePolling<T>(
  url: string | null,
  delayFor: (data: T) => number | null,
): { data: T | undefined; refresh: () => void } {
  const [data, setData] = useState<T>();
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (url === null) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let fetching = false;
    let stopped = false;
    let delay: number | null = null;

    async function poll(): Promise<void> {
      timer = undefined;
      if (url === null || document.hidden || fetching) return;
      fetching = true;
      try {
        const next = await getJson<T>(url);
        if (stopped) return;
        setData(next);
        delay = delayFor(next);
      } catch {
        // Keep the last data and try again, so a backend restart doesn't stop the page.
        delay ??= IDLE_MS;
      } finally {
        fetching = false;
      }
      if (!stopped && delay !== null) {
        timer = setTimeout(() => void poll(), delay);
      }
    }

    function onVisibilityChange(): void {
      if (document.hidden) return;
      clearTimeout(timer);
      void poll();
    }

    void poll();
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [url, delayFor, version]);

  return {
    data,
    refresh: () => {
      setVersion((current) => current + 1);
    },
  };
}
