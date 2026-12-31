from __future__ import annotations

import queue

from .events import BaseEvent


class QueueTooFullError(RuntimeError):
    """Raised when a non-blocking put would overflow a queue."""


type EventQueue[TEvent: BaseEvent] = queue.Queue[TEvent]


def create_event_queue[TEvent: BaseEvent](
    *,
    maxsize: int = 100,
) -> EventQueue[TEvent]:
    """Create a thread-safe queue for events.

    ``maxsize`` follows the semantics of :class:`queue.Queue`.
    """

    return queue.Queue(maxsize=maxsize)


def put_nowait_or_raise[T](
    q: queue.Queue[T],
    item: T,
) -> None:
    """Attempt a non-blocking put, raising :class:`QueueTooFullError` on overflow."""

    try:
        q.put_nowait(item)
    except queue.Full as exc:  # pragma: no cover - tiny helper
        raise QueueTooFullError("queue is full") from exc
