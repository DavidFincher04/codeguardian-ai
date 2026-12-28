"""Demo user seeding script (W0 placeholder; owner W2 replaces it).

After W2 lands, running ``python -m scripts.seed_demo`` creates or updates the
demo user from ``DEMO_USER_EMAIL`` / ``DEMO_USER_PASSWORD`` and prints a
confirmation without printing the password. The W0 placeholder is import-safe
and performs no database access.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    """Placeholder entry point: report that seeding is not implemented yet."""
    del argv
    print("seed_demo: not implemented yet (W2 replaces this placeholder)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
