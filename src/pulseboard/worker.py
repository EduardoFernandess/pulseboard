from __future__ import annotations

import asyncio
import logging

from pulseboard.db import SessionLocal
from pulseboard.services import rebuild_hourly_aggregates

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("pulseboard.worker")


async def run_forever(interval_seconds: int = 30) -> None:
    logger.info("aggregation worker started")
    while True:
        try:
            async with SessionLocal() as db:
                updated = await rebuild_hourly_aggregates(db)
                logger.info("rebuilt aggregates buckets=%s", updated)
        except Exception:  # noqa: BLE001
            logger.exception("aggregation cycle failed")
        await asyncio.sleep(interval_seconds)


def main() -> None:
    asyncio.run(run_forever())


if __name__ == "__main__":
    main()
