from __future__ import annotations

import logging
import queue
import threading
from abc import ABC, abstractmethod

from .events import BaseEvent
from .processor_registry import BaseProcessorSettings

logger = logging.getLogger(__name__)


type EventQueue[TEvent: BaseEvent] = queue.Queue[TEvent]


class EventProcessor[TSettings: BaseProcessorSettings](ABC, threading.Thread):
    """Base class for all event processors.

    Generic over a concrete :class:`BaseProcessorSettings` subclass.

    Supports fanout pattern via separate inbound_queue:
    - Reads from inbound_queue (personal inbox from dispatcher)
    - Publishes new events to event_queue (shared source for dispatcher)
    """

    def __init__(
        self,
        *,
        settings: TSettings,
        event_queue: EventQueue[BaseEvent],
        inbound_queue: EventQueue[BaseEvent] | None = None,
        outbound_queue: queue.Queue[object] | None = None,
        command_queue: queue.Queue[object] | None = None,
        name: str,
    ) -> None:
        super().__init__(name=name, daemon=True)
        self.settings = settings
        self.event_queue = event_queue  # For publishing new events
        self.inbound_queue = (
            inbound_queue or event_queue
        )  # For reading events (defaults to event_queue for backward compat)
        self.outbound_queue = outbound_queue
        self.command_queue = command_queue
        self._stop_event = threading.Event()

    @abstractmethod
    def should_process(self, event: BaseEvent) -> bool:  # pragma: no cover - interface
        """Return True if this processor handles this event type."""

    @abstractmethod
    def process(self, event: BaseEvent) -> None:  # pragma: no cover - interface
        """Process the event."""

    def run(self) -> None:  # pragma: no cover - thin orchestration
        """Main event loop."""

        logger.info("%s started", self.name)

        while not self._stop_event.is_set():
            try:
                event = self.inbound_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            try:
                if self.should_process(event):
                    self.process(event)
            except Exception:
                logger.exception(
                    "%s error processing %s",
                    self.name,
                    getattr(event, "type", "<unknown>"),
                )
            finally:
                self.inbound_queue.task_done()

        logger.info("%s stopped", self.name)

    def stop(self) -> None:
        """Signal the processor to stop."""

        self._stop_event.set()
