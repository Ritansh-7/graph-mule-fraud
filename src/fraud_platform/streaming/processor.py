"""At-least-once local event processing with deduplication and retry recording."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class StreamState:
    seen: set[str] = field(default_factory=set)
    processed: list[dict[str, Any]] = field(default_factory=list)
    failures: list[dict[str, Any]] = field(default_factory=list)


class LocalEventProcessor:
    """Score before updating graph state so an event cannot see itself."""

    def __init__(
        self,
        scorer: Callable[[dict], Awaitable[dict]],
        graph_update: Callable[[dict], Awaitable[None]],
        *,
        max_retries: int = 2,
        queue_size: int = 1000,
    ) -> None:
        self.scorer = scorer
        self.graph_update = graph_update
        self.max_retries = max_retries
        self.queue: asyncio.Queue[dict | None] = asyncio.Queue(maxsize=queue_size)
        self.state = StreamState()

    async def publish(self, event: dict) -> None:
        required = {"event_id", "event_time", "amount", "source_account", "dest_account"}
        missing = required - event.keys()
        if missing:
            raise ValueError(f"event missing required fields: {sorted(missing)}")
        await self.queue.put(event)

    async def run(self) -> None:
        while True:
            event = await self.queue.get()
            try:
                if event is None:
                    return
                event_id = str(event["event_id"])
                if event_id in self.state.seen:
                    continue
                for attempt in range(self.max_retries + 1):
                    try:
                        result = await self.scorer(event)
                        await self.graph_update(event)
                        self.state.seen.add(event_id)
                        self.state.processed.append({"event_id": event_id, "result": result})
                        break
                    except Exception as exc:
                        if attempt >= self.max_retries:
                            self.state.failures.append(
                                {
                                    "event_id": event_id,
                                    "error": type(exc).__name__,
                                    "message": str(exc),
                                }
                            )
                        else:
                            await asyncio.sleep(min(0.05 * 2**attempt, 1.0))
            finally:
                self.queue.task_done()

    async def close(self) -> None:
        await self.queue.put(None)
        await self.queue.join()


async def replay(events: list[dict], processor: LocalEventProcessor) -> StreamState:
    """Replay in event-time order; duplicate event IDs are safely ignored."""
    worker = asyncio.create_task(processor.run())
    for event in sorted(events, key=lambda item: (item["event_time"], item["event_id"])):
        await processor.publish(event)
    await processor.queue.join()
    await processor.close()
    await worker
    return processor.state
