"""Policies, customers and handlers: the records a claim refers to."""

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException

from backend import db

router = APIRouter()


def find_record(connection: sqlite3.Connection, kind: str, record_id: str) -> Any:
    """Return a policy, customer or handler, or raise a 404."""
    record = db.get_record(connection, kind, record_id)
    if record is None:
        raise HTTPException(404, f"No {kind} {record_id}")
    return record


@router.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> dict[str, Any]:
    """Get a policy: the plan, add-ons, purchase date, trip and travelers."""
    with db.connect() as connection:
        return find_record(connection, "policy", policy_id)


@router.get(
    "/api/customers/{customer_id}/claim-history", operation_id="get_claim_history"
)
def get_claim_history(customer_id: str) -> list[dict[str, Any]]:
    """Get a customer's earlier claims, without their personal details."""
    with db.connect() as connection:
        customer = find_record(connection, "customer", customer_id)
    return customer["previous_claims"]


@router.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers."""
    with db.connect() as connection:
        rows = connection.execute(
            "SELECT body FROM records WHERE kind = 'handler' ORDER BY record_id"
        ).fetchall()
    return [json.loads(row["body"]) for row in rows]
