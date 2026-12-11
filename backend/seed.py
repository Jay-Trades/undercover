"""Reset the database: `uv run -m backend.seed`."""

from backend import db

if __name__ == "__main__":
    db.reset()
    print(f"Reset {db.db_path()} from data/")
