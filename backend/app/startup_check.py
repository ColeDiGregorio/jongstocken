"""Refuse to start in prod with unsafe or placeholder settings.

Run before migrations when the api container starts, and by the worker on start:
`python -m app.startup_check` exits 1 and names each problem.
"""

import logging
import sys

from app.config import Settings, get_settings, prod_problems
from app.db.seed import players

log = logging.getLogger("startup_check")


def check(settings: Settings) -> bool:
    """Log every problem; True when it is safe to start."""
    problems = prod_problems(settings)
    for problem in problems:
        log.error("refusing to start: %s", problem)
    if settings.env == "prod":
        for name, _, email in players(settings):
            if email.strip().lower().endswith("@example.com"):
                log.warning(
                    "%s's email is still a placeholder (%s); they can't sign in", name, email
                )
        if not settings.finnhub_api_key.get_secret_value().strip():
            log.warning(
                "FINNHUB_API_KEY is not set; the Research section will be off and the "
                "Wildcard draws ticker rules only"
            )
    return not problems


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    if not check(get_settings()):
        sys.exit(1)


if __name__ == "__main__":
    main()
