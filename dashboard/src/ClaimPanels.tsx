import type { ClaimDetail, Policy } from "./api";
import { label, money, time } from "./format";
import { SignOffForm } from "./SignOffForm";

export function DecisionPanel({
  detail,
  onSignedOff,
}: Readonly<{ detail: ClaimDetail; onSignedOff: () => void }>) {
  const { decision, payment, sign_off: signOff } = detail;
  return (
    <section className="panel">
      <h2>Decision</h2>
      {decision ? (
        <dl>
          <dt>Decision</dt>
          <dd>{label(decision.decision)}</dd>
          <dt>Payout</dt>
          <dd className="mono">{money(decision.payout)}</dd>
          <dt>Reason</dt>
          <dd>{decision.reason}</dd>
          <dt>Policy section</dt>
          <dd>{decision.policy_section}</dd>
          <dt>Payment</dt>
          <dd>
            {payment
              ? `Paid ${money(payment.amount)} on ${payment.paid_at.slice(0, 10)}`
              : "Not paid"}
          </dd>
          {signOff && (
            <>
              <dt>Signed off by</dt>
              <dd>{signOff.handler_name}</dd>
            </>
          )}
        </dl>
      ) : (
        <p>No decision yet.</p>
      )}
      {detail.status === "needs_handler" && (
        <p>
          The agent couldn&apos;t finish this claim, so it&apos;s left for a
          handler. {detail.steps.at(-1)?.text}
        </p>
      )}
      {detail.status === "waiting_for_sign_off" && (
        <>
          <p>
            This payout is over the approval limit, so it waits for a
            handler&apos;s sign-off. Signing off pays it.
          </p>
          <SignOffForm
            claimId={detail.claim.claim_id}
            onSignedOff={onSignedOff}
          />
        </>
      )}
    </section>
  );
}

export function StepsPanel({ detail }: Readonly<{ detail: ClaimDetail }>) {
  return (
    <section className="panel">
      <h2>What the agent did</h2>
      {detail.steps.length === 0 ? (
        <p>The agent hasn&apos;t worked this claim yet.</p>
      ) : (
        <ol className="steps">
          {detail.steps.map((step, index) => (
            <li key={index}>
              <span className="mono step-time">{time(step.at)}</span>
              <span>{step.text}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

/** The sections of the wording and the manual the agent read, from its steps. */
export function ReadingPanel({ detail }: Readonly<{ detail: ClaimDetail }>) {
  const reads = detail.steps.filter((step) => step.text.startsWith("Read "));
  if (reads.length === 0) return null;
  return (
    <section className="panel">
      <h2>What the agent read</h2>
      <ul>
        {reads.map((step, index) => (
          <li key={index}>{step.text.slice("Read ".length)}</li>
        ))}
      </ul>
    </section>
  );
}

export function PolicyPanel({
  policy,
}: Readonly<{ policy: Policy | undefined }>) {
  return (
    <section className="panel">
      <h2>Policy</h2>
      {policy ? (
        <dl>
          <dt>Policy</dt>
          <dd className="mono">{policy.policy_id}</dd>
          <dt>Plan</dt>
          <dd>{label(policy.plan)}</dd>
          <dt>Add-ons</dt>
          <dd>
            {policy.add_ons.length
              ? policy.add_ons.map(label).join(", ")
              : "None"}
          </dd>
          <dt>Bought</dt>
          <dd className="mono">{policy.purchased_on}</dd>
          <dt>Trip</dt>
          <dd>
            {policy.trip.destination},{" "}
            <span className="mono">
              {policy.trip.departs_on} to {policy.trip.returns_on}
            </span>
          </dd>
          <dt>Trip cost</dt>
          <dd className="mono">{money(policy.trip.trip_cost)}</dd>
          <dt>Travelers</dt>
          <dd>{policy.travelers.join(", ")}</dd>
        </dl>
      ) : (
        <p>Loading the policy</p>
      )}
    </section>
  );
}
