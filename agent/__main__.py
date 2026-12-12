"""Run the agent: `uv run -m agent [--cap 5]` or `uv run -m agent CLM-1001`."""

import argparse
import sys

from agent.claim_agent import work_claim
from agent.queue_agent import run_queue


def main(arguments: list[str]) -> None:
    """Work one named claim, or run the queue agent with an optional cap."""
    parser = argparse.ArgumentParser(prog="uv run -m agent")
    parser.add_argument("claim_id", nargs="?", help="work this one claim")
    parser.add_argument("--cap", type=int, help="work at most this many claims")
    options = parser.parse_args(arguments)
    if options.claim_id:
        print(work_claim(options.claim_id))
    else:
        print(run_queue(options.cap))


if __name__ == "__main__":
    main(sys.argv[1:])
