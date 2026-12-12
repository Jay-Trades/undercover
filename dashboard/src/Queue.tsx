import { useCallback } from "react";
import type { ClaimSummary, Run } from "./api";
import { label, money, STATUS_LABELS, STATUSES } from "./format";
import { RunPanel } from "./RunPanel";
import { StatusChip } from "./StatusChip";
import { FAST_MS, queueDelay, runDelay, usePolling } from "./usePolling";

export function Queue() {
  const { data: run } = usePolling<Run>("/api/runs/latest", runDelay);
  // While a run is going, claims start and finish between polls, so poll fast.
  const running = run?.finished_at === null;
  const claimsDelay = useCallback(
    (claims: ClaimSummary[]) => (running ? FAST_MS : queueDelay(claims)),
    [running],
  );
  const { data: claims } = usePolling<ClaimSummary[]>(
    "/api/claims",
    claimsDelay,
  );
  if (!claims) return <p>Loading the queue</p>;

  return (
    <section>
      <h1>Claims queue</h1>
      <RunPanel run={run} />
      <ul className="counts">
        {STATUSES.map((status) => (
          <li key={status} className={`panel count count-${status}`}>
            <span className="count-number mono">
              {claims.filter((claim) => claim.status === status).length}
            </span>
            <span>{STATUS_LABELS[status]}</span>
          </li>
        ))}
      </ul>
      <div className="panel">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Summary</th>
              <th>Type</th>
              <th className="number">Claimed</th>
              <th>Status</th>
              <th>Decision</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id} data-testid={claim.claim_id}>
                <td className="mono">
                  <a href={`#/claims/${claim.claim_id}`}>{claim.claim_id}</a>
                </td>
                <td>{claim.summary}</td>
                <td>{label(claim.claim_type)}</td>
                <td className="number mono">{money(claim.amount_claimed)}</td>
                <td>
                  <StatusChip status={claim.status} />
                </td>
                <td>
                  {claim.decision ? label(claim.decision.decision) : "None yet"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
