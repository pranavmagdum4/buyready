"""Carry paid-call spend from another database into the main one, so LLM_BUDGET_USD stays a true total.

    python -m app.spend /path/to/temporary.db        # into DATABASE_PATH (default buyready.db)

Safe to run more than once: each call is imported only once.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from app import costs
from app.db import Database


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not Path(argv[0]).is_file():
        print("usage: python -m app.spend <source.db>", file=sys.stderr)
        return 2
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    target = os.getenv("DATABASE_PATH", "buyready.db")
    if Path(argv[0]).resolve() == Path(target).resolve():
        print("source and target are the same database", file=sys.stderr)
        return 2
    result = costs.import_calls(Database(argv[0]), Database(target))
    print(f"Imported {result['imported']} calls (${result['imported_usd']}), skipped {result['skipped']}. "
          f"Budget: ${result['spent_usd']} spent of ${result['budget_usd']}, ${result['remaining_usd']} left.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
