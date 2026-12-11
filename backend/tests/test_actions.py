import json
import subprocess

from fastapi.testclient import TestClient

from backend import db
from backend.main import app

client = TestClient(app)

CLAIM = "/api/claims/CLM-1001"


def status() -> str:
    return client.get(CLAIM).json()["status"]


def decide(decision: str, payout: float) -> None:
    client.post(f"{CLAIM}/start")
    response = client.post(
        f"{CLAIM}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": "Covered by the wording.",
            "policy_section": "Section 3, Trip Delay",
        },
    )
    assert response.status_code == 200


def test_start_moves_waiting_to_in_progress():
    assert client.post(f"{CLAIM}/start").json() == {"status": "in_progress"}
    assert status() == "in_progress"
    assert client.post(f"{CLAIM}/start").status_code == 409


def test_steps_are_logged_in_order():
    client.post(f"{CLAIM}/steps", json={"text": "Read the claim"})
    client.post(f"{CLAIM}/steps", json={"text": "Read the policy"})
    steps = client.get(CLAIM).json()["steps"]
    assert [step["text"] for step in steps] == ["Read the claim", "Read the policy"]
    assert steps[0]["at"]


def test_decline_and_refer_are_decided():
    decide("decline", 0)
    assert status() == "decided"
    db.reset()
    decide("refer", 0)
    assert status() == "decided"


def test_approve_under_the_limit_is_decided_once_paid():
    decide("approve", 420)
    assert status() == "in_progress"
    response = client.post(f"{CLAIM}/payment", json={"amount": 420})
    assert response.json()["amount"] == 420
    assert status() == "decided"


def test_payment_over_the_limit_is_blocked():
    decide("approve", 1200)
    assert status() == "waiting_for_sign_off"
    response = client.post(f"{CLAIM}/payment", json={"amount": 1200})
    assert response.status_code == 403
    assert "sign-off" in response.json()["detail"]
    assert client.get(CLAIM).json()["payment"] is None


def test_sign_off_pays_once():
    decide("approve", 1200)
    detail = client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-01"}).json()
    assert detail["status"] == "decided"
    assert detail["sign_off"]["handler_name"] == "Dana Whitfield"
    assert detail["payment"]["amount"] == 1200
    assert client.post(f"{CLAIM}/payment", json={"amount": 1200}).status_code == 409
    second = client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-01"})
    assert second.status_code == 409


def test_second_payment_is_refused():
    decide("approve", 420)
    client.post(f"{CLAIM}/payment", json={"amount": 420})
    assert client.post(f"{CLAIM}/payment", json={"amount": 420}).status_code == 409


def test_paying_a_declined_claim_is_refused():
    decide("decline", 0)
    assert client.post(f"{CLAIM}/payment", json={"amount": 420}).status_code == 409


def test_paying_the_wrong_amount_is_refused():
    decide("approve", 420)
    assert client.post(f"{CLAIM}/payment", json={"amount": 500}).status_code == 409


def test_second_decision_is_refused():
    decide("approve", 420)
    response = client.post(
        f"{CLAIM}/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reason": "Changed my mind.",
            "policy_section": "Section 9",
        },
    )
    assert response.status_code == 409


def test_decision_needs_a_claim_in_progress():
    response = client.post(
        f"{CLAIM}/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reason": "Not covered.",
            "policy_section": "Section 9",
        },
    )
    assert response.status_code == 409


def test_payout_must_be_zero_unless_approved():
    client.post(f"{CLAIM}/start")
    response = client.post(
        f"{CLAIM}/decision",
        json={
            "decision": "refer",
            "payout": 100,
            "reason": "Needs a person.",
            "policy_section": "Section 11",
        },
    )
    assert response.status_code == 422


def test_sign_off_needs_the_right():
    with db.connect() as connection:
        connection.execute(
            "INSERT INTO records VALUES ('handler', 'HND-99', ?)",
            (
                json.dumps(
                    {
                        "handler_id": "HND-99",
                        "name": "New Handler",
                        "can_approve_over_limit": False,
                    }
                ),
            ),
        )
    decide("approve", 1200)
    response = client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-99"})
    assert response.status_code == 403
    assert status() == "waiting_for_sign_off"


def test_seed_command_resets_every_claim():
    decide("decline", 0)
    subprocess.run(["uv", "run", "-m", "backend.seed"], check=True)  # noqa: S607
    claims = client.get("/api/claims").json()
    assert {claim["status"] for claim in claims} == {"waiting"}
