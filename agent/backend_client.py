"""The agents' client for the UnderCover backend: over HTTP, never the database."""

from typing import Any

import httpx

BACKEND_URL = "http://localhost:8000"


def client() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def call(method: str, path: str, body: dict[str, Any] | None = None) -> str:
    """Call the backend and return its reply, errors included, for the model."""
    with client() as backend:
        response = backend.request(method, path, json=body)
    return response.text


def instructions(agent: str) -> str:
    """Return the instructions for the queue agent or the claim agent."""
    with client() as backend:
        return backend.get(f"/api/instructions/{agent}").json()["text"]


def waiting_claims() -> list[dict[str, Any]]:
    """Return the waiting claims in queue order."""
    with client() as backend:
        claims = backend.get("/api/claims").json()
    return [claim for claim in claims if claim["status"] == "waiting"]
