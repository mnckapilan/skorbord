"""In-memory SSE broker: per-subscriber queues, broadcast "changed" pings."""

import asyncio


class Broker:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[str]] = set()

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    def subscribe(self) -> asyncio.Queue[str]:
        # Bounded and coalescing: a slow client only needs to know "something changed".
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=1)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[str]) -> None:
        self._subscribers.discard(queue)

    def publish(self, message: str = "changed") -> None:
        for queue in self._subscribers:
            if queue.full():
                continue  # a ping is already pending; coalesce
            queue.put_nowait(message)
