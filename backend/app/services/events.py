"""In-process async SSE event hub scoped strictly by user_id."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any


class OrderEventHub:
    def __init__(self) -> None:
        self._queues: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, user_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        self._queues[user_id].add(q)
        return q

    def unsubscribe(self, user_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        if user_id in self._queues:
            self._queues[user_id].discard(q)
            if not self._queues[user_id]:
                del self._queues[user_id]

    async def publish(self, user_id: str, event: dict[str, Any]) -> None:
        queues = list(self._queues.get(user_id, set()))
        for q in queues:
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                # Drop oldest event to keep stream responsive
                try:
                    _ = q.get_nowait()
                    q.put_nowait(event)
                except Exception:
                    pass


order_event_hub = OrderEventHub()
