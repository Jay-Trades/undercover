"""Work the queue: `uv run -m agent`, or one claim: `uv run -m agent CLM-1001`."""

import sys

from agent.main import backend, work_claim


def main(claim_ids: list[str]) -> None:
    """Work the given claims, or every waiting claim in queue order."""
    if not claim_ids:
        with backend() as client:
            claims = client.get("/api/claims").json()
        claim_ids = [
            claim["claim_id"] for claim in claims if claim["status"] == "waiting"
        ]
    for claim_id in claim_ids:
        print(f"{claim_id}: working")
        print(work_claim(claim_id))


if __name__ == "__main__":
    main(sys.argv[1:])
