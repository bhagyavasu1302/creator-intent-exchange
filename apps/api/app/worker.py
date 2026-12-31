"""Run background claim maintenance independently from the API."""

import logging
import time

from dotenv import load_dotenv

load_dotenv(encoding="utf-8-sig")

from .catalog import settings
from .db import connect
from .transactions import maintain_claims

log = logging.getLogger("intent_exchange.worker")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    interval = 5
    while True:
        try:
            if maintain_claims() == 0:
                with connect() as conn:
                    interval = float(settings(conn)["worker_interval_seconds"])
                time.sleep(interval)
        except Exception:
            log.exception("Claim maintenance failed")
            time.sleep(interval)


if __name__ == "__main__":
    main()
