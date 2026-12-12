"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal, Self

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, model_validator

from backend import db, documents, runs

INSTRUCTIONS = Path(__file__).parent / "instructions"
MAX_ATTEMPTS = 2

Status = Literal[
    "waiting", "in_progress", "waiting_for_sign_off", "decided", "needs_handler"
]


class Decision(BaseModel):
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0)
    reason: str
    policy_section: str

    @model_validator(mode="after")
    def payout_only_on_approve(self) -> Self:
        if self.decision != "approve" and self.payout != 0:
            raise ValueError("The payout must be 0 unless the claim is approved")
        return self


class Payment(BaseModel):
    amount: float
    paid_at: str


class SignOff(BaseModel):
    handler_id: str
    handler_name: str
    signed_at: str


class Step(BaseModel):
    at: str
    text: str


class ClaimSummary(BaseModel):
    claim_id: str
    summary: str
    claim_type: str
    amount_claimed: float
    status: Status
    decision: Decision | None
    attempts: int


class ClaimDetail(BaseModel):
    claim: dict[str, Any]
    status: Status
    decision: Decision | None
    payment: Payment | None
    sign_off: SignOff | None
    steps: list[Step]


class Text(BaseModel):
    text: str


class NewStep(BaseModel):
    text: str


class NewPayment(BaseModel):
    amount: float


class NewSignOff(BaseModel):
    handler_id: str


class StatusChange(BaseModel):
    status: Status


class Release(BaseModel):
    reason: str


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.ensure_seeded()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)
app.include_router(runs.router)
app.include_router(documents.router)


def parse(value: str | None) -> Any:
    """Turn a JSON column back into a value, keeping NULL as None."""
    return json.loads(value) if value else None


def find_claim(connection: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return a claim's row, or raise a 404."""
    row = connection.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    return row


def find_record(connection: sqlite3.Connection, kind: str, record_id: str) -> Any:
    """Return a policy, customer or handler, or raise a 404."""
    record = db.get_record(connection, kind, record_id)
    if record is None:
        raise HTTPException(404, f"No {kind} {record_id}")
    return record


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[ClaimSummary]:
    """List every claim in queue order, with its status and decision."""
    with db.connect() as connection:
        rows = connection.execute("SELECT * FROM claims ORDER BY position").fetchall()
    summaries = []
    for row in rows:
        claim = json.loads(row["body"])
        summaries.append(
            ClaimSummary(
                claim_id=claim["claim_id"],
                summary=claim["summary"],
                claim_type=claim["claim_type"],
                amount_claimed=claim["amount_claimed"],
                status=row["status"],
                decision=parse(row["decision"]),
                attempts=row["attempts"],
            )
        )
    return summaries


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> ClaimDetail:
    """Get a claim in full, with its decision, payment, sign-off and steps."""
    with db.connect() as connection:
        row = find_claim(connection, claim_id)
        steps = connection.execute(
            "SELECT at, text FROM steps WHERE claim_id = ? ORDER BY rowid", (claim_id,)
        ).fetchall()
    return ClaimDetail(
        claim=json.loads(row["body"]),
        status=row["status"],
        decision=parse(row["decision"]),
        payment=parse(row["payment"]),
        sign_off=parse(row["sign_off"]),
        steps=[Step(at=step["at"], text=step["text"]) for step in steps],
    )


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> dict[str, Any]:
    """Get a policy: the plan, add-ons, purchase date, trip and travelers."""
    with db.connect() as connection:
        return find_record(connection, "policy", policy_id)


@app.get("/api/customers/{customer_id}/claim-history", operation_id="get_claim_history")
def get_claim_history(customer_id: str) -> list[dict[str, Any]]:
    """Get a customer's earlier claims, without their personal details."""
    with db.connect() as connection:
        customer = find_record(connection, "customer", customer_id)
    return customer["previous_claims"]


@app.get("/api/instructions/{agent}", operation_id="get_instructions")
def get_instructions(agent: Literal["queue", "claim"]) -> Text:
    """Get the instructions for running the queue or for working a claim."""
    return Text(text=(INSTRUCTIONS / f"{agent}.md").read_text(encoding="utf-8"))


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers."""
    with db.connect() as connection:
        rows = connection.execute(
            "SELECT body FROM records WHERE kind = 'handler' ORDER BY record_id"
        ).fetchall()
    return [json.loads(row["body"]) for row in rows]


def approval_limit() -> float:
    """Return the payout above which a handler must sign off."""
    return db.load("company.json")["payout_approval_limit"]


def pay(connection: sqlite3.Connection, claim_id: str, amount: float) -> Payment:
    """Record the payment and mark the claim decided."""
    payment = Payment(amount=amount, paid_at=db.now())
    connection.execute(
        "UPDATE claims SET payment = ?, status = 'decided' WHERE claim_id = ?",
        (payment.model_dump_json(), claim_id),
    )
    return payment


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> StatusChange:
    """Mark a waiting claim as in progress."""
    with db.connect() as connection:
        row = find_claim(connection, claim_id)
        if row["status"] != "waiting":
            raise HTTPException(409, f"{claim_id} is {row['status']}, not waiting")
        connection.execute(
            "UPDATE claims SET status = 'in_progress' WHERE claim_id = ?", (claim_id,)
        )
    return StatusChange(status="in_progress")


def add_step(connection: sqlite3.Connection, claim_id: str, text: str) -> Step:
    """Append a step to a claim's log."""
    step = Step(at=db.now(), text=text)
    connection.execute(
        "INSERT INTO steps VALUES (?, ?, ?)", (claim_id, step.at, step.text)
    )
    return step


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, new_step: NewStep) -> Step:
    """Add a step to a claim's log of what the agent is doing."""
    with db.connect() as connection:
        find_claim(connection, claim_id)
        return add_step(connection, claim_id, new_step.text)


@app.post("/api/claims/{claim_id}/release", operation_id="release_claim")
def release_claim(claim_id: str, release: Release) -> StatusChange:
    """Put a failed claim back in the queue, or leave it for a handler."""
    with db.connect() as connection:
        row = find_claim(connection, claim_id)
        if row["status"] != "in_progress":
            raise HTTPException(409, f"{claim_id} is {row['status']}, not in progress")
        attempts = row["attempts"] + 1
        retry = attempts < MAX_ATTEMPTS and not row["decision"]
        status: Status = "waiting" if retry else "needs_handler"
        connection.execute(
            "UPDATE claims SET status = ?, attempts = ? WHERE claim_id = ?",
            (status, attempts, claim_id),
        )
        outcome = "back in the queue" if retry else "left for a handler"
        add_step(
            connection, claim_id, f"Failed: {release.reason} The claim is {outcome}."
        )
    return StatusChange(status=status)


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, decision: Decision) -> StatusChange:
    """Record the decision on a claim in progress: approve, decline or refer."""
    if decision.decision != "approve":
        status: Status = "decided"
    elif decision.payout > approval_limit():
        status = "waiting_for_sign_off"
    else:
        status = "in_progress"
    with db.connect() as connection:
        row = find_claim(connection, claim_id)
        if row["decision"]:
            raise HTTPException(409, f"{claim_id} already has a decision")
        if row["status"] != "in_progress":
            raise HTTPException(409, f"{claim_id} is {row['status']}, not in progress")
        connection.execute(
            "UPDATE claims SET decision = ?, status = ? WHERE claim_id = ?",
            (decision.model_dump_json(), status, claim_id),
        )
    return StatusChange(status=status)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, new_payment: NewPayment) -> Payment:
    """Pay an approved claim its payout, if it needs no handler's sign-off."""
    with db.connect() as connection:
        row = find_claim(connection, claim_id)
        decision = parse(row["decision"])
        if not decision or decision["decision"] != "approve":
            raise HTTPException(409, f"{claim_id} is not approved")
        if row["payment"]:
            raise HTTPException(409, f"{claim_id} has already been paid")
        if round(new_payment.amount, 2) != round(decision["payout"], 2):
            raise HTTPException(
                409, f"The amount must equal the approved payout, {decision['payout']}"
            )
        if new_payment.amount > approval_limit():
            raise HTTPException(
                403,
                "A payout over the approval limit waits for a handler's sign-off. "
                "The handler pays it when they sign off.",
            )
        return pay(connection, claim_id, new_payment.amount)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, new_sign_off: NewSignOff) -> ClaimDetail:
    """Sign off a payout over the approval limit as a handler, which pays it."""
    with db.connect() as connection:
        row = find_claim(connection, claim_id)
        handler = find_record(connection, "handler", new_sign_off.handler_id)
        if not handler["can_approve_over_limit"]:
            raise HTTPException(403, f"{handler['name']} can't sign off this payout")
        if row["status"] != "waiting_for_sign_off":
            raise HTTPException(
                409, f"{claim_id} is {row['status']}, not waiting for sign-off"
            )
        sign_off = SignOff(
            handler_id=handler["handler_id"],
            handler_name=handler["name"],
            signed_at=db.now(),
        )
        connection.execute(
            "UPDATE claims SET sign_off = ? WHERE claim_id = ?",
            (sign_off.model_dump_json(), claim_id),
        )
        pay(connection, claim_id, parse(row["decision"])["payout"])
    return get_claim(claim_id)
