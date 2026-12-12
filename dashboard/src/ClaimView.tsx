import type { ClaimDetail, Policy } from "./api";
import {
  DecisionPanel,
  PolicyPanel,
  ReadingPanel,
  StepsPanel,
} from "./ClaimPanels";
import { label, money } from "./format";
import { StatusChip } from "./StatusChip";
import { claimDelay, never, usePolling } from "./usePolling";

export function ClaimView({ claimId }: Readonly<{ claimId: string }>) {
  const { data: detail, refresh } = usePolling<ClaimDetail>(
    `/api/claims/${claimId}`,
    claimDelay,
  );
  const { data: policy } = usePolling<Policy>(
    detail ? `/api/policies/${detail.claim.policy_id}` : null,
    never,
  );
  if (!detail) return <p>Loading {claimId}</p>;
  const { claim } = detail;

  return (
    <article>
      <p>
        <a href="#/">Back to the queue</a>
      </p>
      <header className="claim-header">
        <h1 className="mono">{claim.claim_id}</h1>
        <StatusChip status={detail.status} />
      </header>
      <p className="claim-summary">{claim.summary}</p>
      <div className="claim-grid">
        <div className="column">
          <section className="panel">
            <h2>The customer&apos;s story</h2>
            <p className="meta">
              {label(claim.claim_type)} in {claim.incident_location} on{" "}
              <span className="mono">{claim.incident_date}</span>, submitted{" "}
              <span className="mono">{claim.submitted_on}</span>
            </p>
            <p>{claim.story}</p>
          </section>
          <section className="panel">
            <h2>Items claimed</h2>
            <table>
              <tbody>
                {claim.items.map((item) => (
                  <tr key={item.description}>
                    <td>{item.description}</td>
                    <td>{label(item.category)}</td>
                    <td className="number mono">{money(item.amount)}</td>
                  </tr>
                ))}
                <tr className="total">
                  <td colSpan={2}>Total claimed</td>
                  <td className="number mono">{money(claim.amount_claimed)}</td>
                </tr>
              </tbody>
            </table>
          </section>
          <section className="panel">
            <h2>Documents</h2>
            {claim.documents.map((document) => (
              <div key={document.name} className="document">
                <h3>
                  {document.name}{" "}
                  <span className="meta">{label(document.type)}</span>
                </h3>
                <pre>{document.content}</pre>
              </div>
            ))}
          </section>
        </div>
        <div className="column">
          <DecisionPanel detail={detail} onSignedOff={refresh} />
          <ReadingPanel detail={detail} />
          <StepsPanel detail={detail} />
          <PolicyPanel policy={policy} />
        </div>
      </div>
    </article>
  );
}
