import asyncio
import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import AsyncGenerator


class OrderEventBroker:
    """In-process pub/sub for real-time SSE audit event streaming."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)

    def subscribe(self, order_code: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers[order_code].add(q)
        return q

    def unsubscribe(self, order_code: str, q: asyncio.Queue) -> None:
        self._subscribers[order_code].discard(q)
        if not self._subscribers[order_code]:
            self._subscribers.pop(order_code, None)

    def publish(self, order_code: str, event_payload: dict) -> None:
        for q in list(self._subscribers.get(order_code, ())):
            try:
                q.put_nowait(event_payload)
            except asyncio.QueueFull:
                pass


broker = OrderEventBroker()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def format_hms(dt: datetime | None = None) -> str:
    target = dt or utc_now()
    return target.strftime("%H:%M:%S")


async def sse_event_stream(order_code: str, initial_events: list[dict]) -> AsyncGenerator[str, None]:
    for ev in initial_events:
        yield f"data: {json.dumps(ev)}\n\n"

    q = broker.subscribe(order_code)
    try:
        while True:
            try:
                ev = await asyncio.wait_for(q.get(), timeout=15.0)
                yield f"data: {json.dumps(ev)}\n\n"
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
    finally:
        broker.unsubscribe(order_code, q)
