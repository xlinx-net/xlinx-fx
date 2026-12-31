"""Event dispatcher with fanout semantics for multi-consumer event processing."""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable

from .events import BaseEvent

logger = logging.getLogger(__name__)


class EventDispatcher(threading.Thread):
    """Dispatches events from a source queue to multiple subscriber queues (fanout).

    Similar to RabbitMQ's topic exchange pattern but in-process. Each event from
    the source queue is copied to every subscriber's queue, optionally filtered.

    Usage:
        source_queue = queue.Queue()
        dispatcher = EventDispatcher(source_queue)

        # Subscribe with optional filter
        processor_inbox = dispatcher.subscribe("processor_1", maxsize=100)
        ha_inbox = dispatcher.subscribe("ha_publisher",
                                        filter=lambda e: e.type == "barcode_scanned",
                                        maxsize=50)

        dispatcher.start()

        # Source publishes once, all subscribers receive it
        source_queue.put(BarcodeScanned(...))
    """

    def __init__(
        self,
        source_queue: queue.Queue[BaseEvent],
        name: str = "EventDispatcher",
    ):
        super().__init__(name=name, daemon=True)
        self.source_queue = source_queue
        self._subscribers: dict[
            str, tuple[queue.Queue[BaseEvent], Callable[[BaseEvent], bool] | None]
        ] = {}
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

    def subscribe(
        self,
        name: str,
        *,
        filter: Callable[[BaseEvent], bool] | None = None,
        maxsize: int = 100,
    ) -> queue.Queue[BaseEvent]:
        """Subscribe to events with an optional filter.

        Args:
            name: Unique name for this subscriber (for logging)
            filter: Optional predicate function; only events where filter(event) is True are delivered
            maxsize: Maximum size of the subscriber's inbox queue

        Returns:
            Queue that will receive filtered events
        """
        with self._lock:
            if name in self._subscribers:
                raise ValueError(f"Subscriber '{name}' already exists")

            inbox = queue.Queue(maxsize=maxsize)
            self._subscribers[name] = (inbox, filter)
            logger.debug(
                f"Subscribed '{name}' with maxsize={maxsize}, filter={'yes' if filter else 'no'}"
            )
            return inbox

    def unsubscribe(self, name: str) -> None:
        """Remove a subscriber."""
        with self._lock:
            if name in self._subscribers:
                del self._subscribers[name]
                logger.debug(f"Unsubscribed '{name}'")

    def run(self) -> None:
        """Main dispatch loop."""
        logger.info(f"{self.name} started with {len(self._subscribers)} subscriber(s)")

        while not self._stop_event.is_set():
            try:
                # Get next event from source
                event = self.source_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            # Fan out to all subscribers
            with self._lock:
                subscribers = list(self._subscribers.items())

            for sub_name, (inbox, filter_fn) in subscribers:
                # Apply filter if present
                if filter_fn and not filter_fn(event):
                    continue

                # Try to deliver with timeout to avoid blocking forever
                try:
                    inbox.put(event, timeout=0.1)
                except queue.Full:
                    logger.warning(
                        f"Fanout drop: subscriber '{sub_name}' queue full "
                        f"(event type: {getattr(event, 'type', 'unknown')})"
                    )

            # Mark source task done
            self.source_queue.task_done()

        logger.info(f"{self.name} stopped")

    def stop(self) -> None:
        """Signal the dispatcher to stop."""
        self._stop_event.set()
