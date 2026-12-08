"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from backend import db

INSTRUCTIONS = Path(__file__).parent / "instructions.md"

Status = Literal["waiting", "in_progress", "waiting_for_sign_off", "decided"]


class Decision(BaseModel):
    decision: Literal["approve", "decline", "refer"]
    payout: float
    reason: str
    policy_section: str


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


class ClaimDetail(BaseModel):
    claim: dict[str, Any]
    status: Status
    decision: Decision | None
    payment: Payment | None
    sign_off: SignOff | None
    steps: list[Step]


class Text(BaseModel):
    text: str


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.ensure_seeded()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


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


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> Text:
    """Get the policy wording, the contract that decisions follow."""
    return Text(text=(db.DATA / "policy_wording.md").read_text(encoding="utf-8"))


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Text:
    """Get the UnderCover Agent's instructions."""
    return Text(text=INSTRUCTIONS.read_text(encoding="utf-8"))


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers."""
    with db.connect() as connection:
        rows = connection.execute(
            "SELECT body FROM records WHERE kind = 'handler' ORDER BY record_id"
        ).fetchall()
    return [json.loads(row["body"]) for row in rows]
