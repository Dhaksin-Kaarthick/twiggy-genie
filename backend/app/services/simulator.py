"""Background order lifecycle simulator.

Advances active orders through:
    PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import get_settings
from app.database import AsyncSessionLocal
from app.models import Order
from app.services.commerce import advance_order_status

logger = logging.getLogger("twiggy.simulator")

NEXT_STATUS_MAP: dict[str, tuple[str, str]] = {
    "PLACED": ("ACCEPTED", "Restaurant confirmed your order"),
    "ACCEPTED": ("PREPARING", "Chef has started preparing your dishes"),
    "PREPARING": ("OUT_FOR_DELIVERY", "Delivery partner picked up your order"),
    "OUT_FOR_DELIVERY": ("DELIVERED", "Order delivered safely"),
}


async def run_simulator_tick() -> int:
    settings = get_settings()
    interval = max(2, int(settings.SIMULATOR_INTERVAL_SECONDS))
    advanced = 0
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(Order).where(Order.status.in_(list(NEXT_STATUS_MAP.keys())))
        )
        orders = res.scalars().all()
        now = datetime.now(timezone.utc)
        for order in orders:
            updated = order.updated_at or order.created_at
            if updated is None:
                continue
            elapsed = (now - updated).total_seconds()
            if elapsed >= interval:
                next_status, note = NEXT_STATUS_MAP[order.status]
                result = await advance_order_status(db, order.id, next_status, note, actor="simulator")
                if result is not None:
                    advanced += 1
                    logger.info("Simulated order %s -> %s", order.id, next_status)
    return advanced


async def simulator_loop(stop_event: asyncio.Event) -> None:
    logger.info("Order simulator started (interval=%ss)", get_settings().SIMULATOR_INTERVAL_SECONDS)
    while not stop_event.is_set():
        try:
            await run_simulator_tick()
        except Exception as exc:
            logger.exception("Simulator tick error: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=3.0)
        except asyncio.TimeoutError:
            pass
    logger.info("Order simulator stopped")
