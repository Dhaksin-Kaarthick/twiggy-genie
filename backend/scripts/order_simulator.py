"""Standalone CLI order lifecycle simulator for Twiggy Genie.

Run this if you disable ENABLE_EMBEDDED_SIMULATOR in the Commerce API:
    cd backend
    ./.venv/bin/python scripts/order_simulator.py
"""
from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.simulator import simulator_loop

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")


async def main() -> None:
    stop_event = asyncio.Event()
    try:
        await simulator_loop(stop_event)
    except KeyboardInterrupt:
        stop_event.set()


if __name__ == "__main__":
    asyncio.run(main())
