"""Queue runs: each run's cap, to-do list and summary, for the dashboard."""

import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend import db

router = APIRouter()


class Todo(BaseModel):
    text: str
    status: Literal["pending", "in_progress", "completed", "needs_handler"]


class Run(BaseModel):
    run_id: int
    started_at: str
    cap: int | None
    todos: list[Todo]
    summary: str | None
    finished_at: str | None


class NewRun(BaseModel):
    cap: int | None


class Todos(BaseModel):
    todos: list[Todo]


class Summary(BaseModel):
    summary: str


def find_run(run_id: int) -> Run:
    """Return a run, or raise a 404."""
    with db.connect() as connection:
        row = connection.execute(
            "SELECT * FROM runs WHERE run_id = ?", (run_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(404, f"No run {run_id}")
    return Run(**{**dict(row), "todos": json.loads(row["todos"])})


@router.post("/api/runs", operation_id="start_run")
def start_run(new_run: NewRun) -> Run:
    """Start a run of the queue, capped at a number of claims or not."""
    with db.connect() as connection:
        cursor = connection.execute(
            "INSERT INTO runs (started_at, cap) VALUES (?, ?)", (db.now(), new_run.cap)
        )
    return find_run(cursor.lastrowid or 0)


@router.put("/api/runs/{run_id}/todos", operation_id="write_todos")
def write_todos(run_id: int, todos: Todos) -> Run:
    """Replace a run's to-do list."""
    find_run(run_id)
    with db.connect() as connection:
        connection.execute(
            "UPDATE runs SET todos = ? WHERE run_id = ?",
            (json.dumps([todo.model_dump() for todo in todos.todos]), run_id),
        )
    return find_run(run_id)


@router.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, summary: Summary) -> Run:
    """Finish a run with a short summary for the handlers."""
    find_run(run_id)
    with db.connect() as connection:
        connection.execute(
            "UPDATE runs SET summary = ?, finished_at = ? WHERE run_id = ?",
            (summary.summary, db.now(), run_id),
        )
    return find_run(run_id)


@router.get("/api/runs/latest", operation_id="get_latest_run")
def get_latest_run() -> Run:
    """Get the latest run of the queue, with its to-do list."""
    with db.connect() as connection:
        row = connection.execute("SELECT MAX(run_id) AS run_id FROM runs").fetchone()
    if row["run_id"] is None:
        raise HTTPException(404, "No runs yet")
    return find_run(row["run_id"])
